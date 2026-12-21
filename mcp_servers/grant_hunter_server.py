"""
grant_hunter_server.py

MCP Server for grant hunting automation:
- Search grants.gov with filters
- Get grant opportunity details
- Download application packages
- Extract requirements checklists
- Auto-fill standard forms (SF-424, etc.)
- Track grant applications
- Search the nightly ranked list of contract bids, SBIR/STTR topics and grants
- Read the government contracts handover note
"""

import asyncio
import json
import os
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

server = Server("grant-hunter")

# Configuration
BROWSER_PROFILE_DIR = os.path.join(
    os.environ.get("ODYSSEUS_BROWSER_PROFILE", "/home/opc/odysseus/data/browser-profile"), "grant-hunter")
BROWSER_EXECUTABLE = os.environ.get("ODYSSEUS_BROWSER_EXECUTABLE", "/opt/google/chrome/chrome")
GRANTS_DOWNLOAD_DIR = Path(os.environ.get("GRANTS_DOWNLOAD_DIR", "/home/opc/odysseus/data/grants"))

# Written nightly by ~/scripts/grants_finder.py (Grants.gov, DoD SBIR/STTR, SAM.gov)
GOV_OPPORTUNITIES_FILE = Path(os.environ.get("GOV_OPPORTUNITIES_FILE", "/home/opc/skynet/grants/latest.json"))
GOV_HANDOVER_FILE = Path(os.environ.get(
    "GOV_HANDOVER_FILE", "/home/opc/obsidian-git-staging/Infrastructure/Skynet/Gov contracts handover.md"))

GRANTS_DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Grant application tracking
grant_applications: List[Dict] = []

@server.list_tools()
async def list_tools() -> List[Tool]:
    return [
        Tool(
            name="search_gov_opportunities",
            description="Search the saved list of US government opportunities ranked for Zach: SAM.gov contract bids, "
                        "DARPA BAAs, DoD SBIR/STTR topics and Grants.gov grants. Read-only and uses no API quota. "
                        "Use it first for contracts, bids, SBIR/STTR or 'what should I apply for'.",
            inputSchema={
                "type": "object",
                "properties": {
                    "keywords": {"type": "array", "items": {"type": "string"}, "description": "Match any of these words in the title, agency or ID"},
                    "source": {"type": "string", "enum": ["all", "SAM.gov", "DoD SBIR/STTR", "Grants.gov", "DARPA"], "default": "all"},
                    "deadline_before": {"type": "string", "description": "Deadline on or before (YYYY-MM-DD)"},
                    "min_score": {"type": "number", "description": "Lowest fit score to include"},
                    "new_within_days": {"type": "integer", "description": "Only items the nightly scan first found in the last N days"},
                    "limit": {"type": "integer", "description": "Maximum results", "default": 15},
                },
            },
        ),
        Tool(
            name="read_gov_contracts_handover",
            description="Read Zach's government contracts handover note: ground rules, top target, solicitation rules and next steps. Read-only.",
            inputSchema={"type": "object", "properties": {}},
        ),
        Tool(
            name="search_grants_gov",
            description="Search grants.gov with comprehensive filters",
            inputSchema={
                "type": "object",
                "properties": {
                    "keywords": {"type": "array", "items": {"type": "string"}, "description": "Search keywords (e.g., ['artificial intelligence', 'machine learning', 'climate'])"},
                    "agencies": {"type": "array", "items": {"type": "string"}, "description": "Funding agencies (e.g., ['NSF', 'DOE', 'NIH', 'DOD', 'EPA'])"},
                    "eligibility": {"type": "array", "items": {"type": "string"}, "description": "Eligibility types (e.g., ['University', 'Nonprofit', 'Small Business', 'Individual'])"},
                    "funding_types": {"type": "array", "items": {"type": "string"}, "description": "Funding instrument types (e.g., ['Grant', 'Cooperative Agreement', 'Contract'])"},
                    "deadline_after": {"type": "string", "description": "Deadline after date (YYYY-MM-DD)"},
                    "deadline_before": {"type": "string", "description": "Deadline before date (YYYY-MM-DD)"},
                    "funding_min": {"type": "number", "description": "Minimum award amount"},
                    "funding_max": {"type": "number", "description": "Maximum award amount"},
                    "opportunity_status": {"type": "string", "enum": ["Posted", "Forecast", "Closed", "Archived"], "default": "Posted"},
                    "limit": {"type": "integer", "description": "Maximum results", "default": 50},
                },
                "required": ["keywords"],
            },
        ),
        Tool(
            name="get_grant_details",
            description="Fetch full grant opportunity details and requirements",
            inputSchema={
                "type": "object",
                "properties": {
                    "opportunity_id": {"type": "string", "description": "Grant opportunity ID from search results"},
                },
                "required": ["opportunity_id"],
            },
        ),
        Tool(
            name="download_grant_package",
            description="Download application package (forms, instructions, templates)",
            inputSchema={
                "type": "object",
                "properties": {
                    "opportunity_id": {"type": "string", "description": "Grant opportunity ID"},
                    "extract": {"type": "boolean", "description": "Auto-extract ZIP contents", "default": True},
                },
                "required": ["opportunity_id"],
            },
        ),
        Tool(
            name="extract_requirements",
            description="Parse grant package into structured requirements checklist",
            inputSchema={
                "type": "object",
                "properties": {
                    "package_path": {"type": "string", "description": "Path to extracted grant package directory"},
                },
                "required": ["package_path"],
            },
        ),
        Tool(
            name="fill_standard_form",
            description="Auto-fill standard federal forms (SF-424, SF-424A, SF-424B, etc.)",
            inputSchema={
                "type": "object",
                "properties": {
                    "form_type": {"type": "string", "enum": ["SF-424", "SF-424A", "SF-424B", "SF-424C", "SF-LLL", "Other"], "description": "Form type to fill"},
                    "form_path": {"type": "string", "description": "Path to PDF form template"},
                    "output_path": {"type": "string", "description": "Output path for filled form"},
                    "applicant_data": {
                        "type": "object",
                        "description": "Applicant/organization data",
                        "properties": {
                            "legal_name": {"type": "string"},
                            "dba_name": {"type": "string"},
                            "uei": {"type": "string", "description": "Unique Entity Identifier (SAM.gov)"},
                            "ein": {"type": "string", "description": "Employer Identification Number"},
                            "address": {"type": "object", "properties": {"street": {"type": "string"}, "city": {"type": "string"}, "state": {"type": "string"}, "zip": {"type": "string"}, "country": {"type": "string"}}},
                            "contact": {"type": "object", "properties": {"name": {"type": "string"}, "phone": {"type": "string"}, "email": {"type": "string"}}},
                            "congressional_district": {"type": "string"},
                            "project_title": {"type": "string"},
                            "project_description": {"type": "string"},
                            "funding_requested": {"type": "number"},
                            "project_start_date": {"type": "string"},
                            "project_end_date": {"type": "string"},
                            "budget_categories": {"type": "array", "items": {"type": "object", "properties": {"category": {"type": "string"}, "amount": {"type": "number"}}}},
                        },
                        "required": ["legal_name", "uei", "ein"],
                    },
                },
                "required": ["form_type", "form_path", "output_path", "applicant_data"],
            },
        ),
        Tool(
            name="track_grant_application",
            description="Log and track grant application progress",
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["log", "update", "list", "stats", "deadlines"], "description": "Action to perform"},
                    "opportunity_id": {"type": "string"},
                    "opportunity_title": {"type": "string"},
                    "agency": {"type": "string"},
                    "status": {"type": "string", "enum": ["researching", "preparing", "internal_review", "submitted", "under_review", "awarded", "rejected", "withdrawn"]},
                    "deadline": {"type": "string", "description": "Submission deadline (YYYY-MM-DD)"},
                    "submission_date": {"type": "string", "description": "Actual submission date (YYYY-MM-DD)"},
                    "award_amount": {"type": "number"},
                    "notes": {"type": "string"},
                    "documents_prepared": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="generate_narrative_outline",
            description="Generate structured narrative outline based on grant requirements",
            inputSchema={
                "type": "object",
                "properties": {
                    "opportunity_id": {"type": "string"},
                    "requirements": {"type": "object", "description": "Parsed requirements from extract_requirements"},
                    "project_concept": {"type": "string", "description": "Your project concept summary"},
                    "team_expertise": {"type": "string", "description": "Team qualifications summary"},
                    "preliminary_data": {"type": "string", "description": "Any preliminary data/results"},
                },
                "required": ["opportunity_id", "requirements", "project_concept"],
            },
        ),
    ]

@server.call_tool()
async def call_tool(name: str, arguments: Dict[str, Any]) -> List[TextContent]:
    try:
        if name == "search_gov_opportunities":
            return await _search_gov_opportunities(arguments)
        elif name == "read_gov_contracts_handover":
            return await _read_gov_contracts_handover()
        elif name == "search_grants_gov":
            return await _search_grants_gov(arguments)
        elif name == "get_grant_details":
            return await _get_grant_details(arguments)
        elif name == "download_grant_package":
            return await _download_grant_package(arguments)
        elif name == "extract_requirements":
            return await _extract_requirements(arguments)
        elif name == "fill_standard_form":
            return await _fill_standard_form(arguments)
        elif name == "track_grant_application":
            return await _track_grant_application(arguments)
        elif name == "generate_narrative_outline":
            return await _generate_narrative_outline(arguments)
        else:
            return [TextContent(type="text", text=f"Unknown tool: {name}")]
    except Exception as e:
        return [TextContent(type="text", text=f"Error in {name}: {str(e)}")]

async def _get_browser_context():
    """Open the installed browser as itself: no automation hiding."""
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        raise RuntimeError("playwright is required. Install it in the Odysseus venv: pip install playwright")

    os.makedirs(BROWSER_PROFILE_DIR, exist_ok=True)
    playwright = await async_playwright().start()
    try:
        browser = await playwright.chromium.launch_persistent_context(
            user_data_dir=BROWSER_PROFILE_DIR,
            executable_path=BROWSER_EXECUTABLE if os.path.exists(BROWSER_EXECUTABLE) else None,
            headless=not os.environ.get("DISPLAY"),
            args=["--no-first-run", "--no-default-browser-check"],
            viewport={"width": 1366, "height": 768},
            locale="en-US",
            accept_downloads=True,
        )
    except Exception:
        await playwright.stop()
        raise
    return playwright, browser

async def human_scroll(page, direction="down", steps=3):
    for _ in range(steps):
        if direction == "down":
            await page.mouse.wheel(0, random.randint(300, 800))
        else:
            await page.mouse.wheel(0, random.randint(-800, -300))
        await asyncio.sleep(random.uniform(0.3, 0.8))

# ============================================================
# SAVED GOVERNMENT OPPORTUNITIES (contracts, SBIR/STTR, grants)
# ============================================================

def _opportunity_date(value):
    value = (value or "").strip()
    for fmt, size in (("%Y-%m-%d", 10), ("%m/%d/%Y", 10), ("%b %d, %Y", 12)):
        try:
            return datetime.strptime(value[:size].strip(), fmt).date()
        except ValueError:
            continue
    return None


async def _search_gov_opportunities(args: Dict) -> List[TextContent]:
    if not GOV_OPPORTUNITIES_FILE.exists():
        return [TextContent(type="text", text=f"No saved list at {GOV_OPPORTUNITIES_FILE}. Run ~/scripts/grants_finder.py first.")]
    saved = json.loads(GOV_OPPORTUNITIES_FILE.read_text())
    today = datetime.now().date()
    words = [w.lower() for w in args.get("keywords") or [] if w.strip()]
    source = args.get("source") or "all"
    before = datetime.strptime(args["deadline_before"], "%Y-%m-%d").date() if args.get("deadline_before") else None
    limit = max(1, min(int(args.get("limit") or 15), 100))
    new_since = (today - timedelta(days=int(args["new_within_days"]))).isoformat() if args.get("new_within_days") is not None else None

    by_source: Dict[str, int] = {}
    matches = []
    for item in saved.get("items", []):
        by_source[item.get("source")] = by_source.get(item.get("source"), 0) + 1
        text = " ".join(str(item.get(k) or "") for k in ("title", "agency", "id", "program")).lower()
        closes = _opportunity_date(item.get("close"))
        if closes and closes < today:
            continue
        if source == "DARPA":
            if "darpa" not in text and "defense advanced research" not in text:
                continue
        elif source != "all" and item.get("source") != source:
            continue
        # Whole words, so "ai" does not match "maintenance"
        if words and not any(re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", text) for w in words):
            continue
        if before and (not closes or closes > before):
            continue
        if args.get("min_score") is not None and (item.get("score") or 0) < args["min_score"]:
            continue
        if new_since and (item.get("first_seen") or "") < new_since:
            continue
        matches.append({**item, "close": closes.isoformat() if closes else None,
                        "days_left": (closes - today).days if closes else None})

    result = {
        "list_generated": saved.get("generated"),
        "saved_by_source": by_source,
        "matches": len(matches),
        "results": matches[:limit],
        "note": "Screening list only. Check deadlines, set-asides and eligibility on the official page. Never submit for Zach.",
    }
    warnings = []
    if not by_source.get("SAM.gov"):
        warnings.append("The saved list has no SAM.gov contract bids; none may match, or SAM.gov did not answer.")
    if saved.get("errors"):
        warnings.append("Some requests failed in the last scan, so these sources may be incomplete or older: " + ", ".join(saved["errors"]))
    generated = _opportunity_date(saved.get("generated"))
    if generated and (today - generated).days > 2:
        warnings.append(f"The nightly scan last finished on {generated}; the list may be out of date.")
    if warnings:
        result["warnings"] = warnings
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def _read_gov_contracts_handover() -> List[TextContent]:
    if not GOV_HANDOVER_FILE.exists():
        return [TextContent(type="text", text=f"Handover note not found: {GOV_HANDOVER_FILE}")]
    return [TextContent(type="text", text=GOV_HANDOVER_FILE.read_text(encoding="utf-8"))]


# ============================================================
# GRANTS.GOV SEARCH
# ============================================================

GRANTS_GOV_SEARCH_URL = "https://api.grants.gov/v1/api/search2"


def _grants_date(value):
    try:
        return datetime.strptime((value or "").strip(), "%m/%d/%Y")
    except ValueError:
        return None


async def _search_grants_gov(args: Dict) -> List[TextContent]:
    """Search through the official Grants.gov API. It needs no browser or key."""
    import html
    import httpx

    limit = max(1, min(int(args.get("limit", 50)), 200))
    status = {"Posted": "posted", "Forecast": "forecasted", "Closed": "closed",
              "Archived": "archived"}.get(args.get("opportunity_status", "Posted"), "posted")
    agencies = [a.lower() for a in args.get("agencies", [])]
    after = datetime.strptime(args["deadline_after"], "%Y-%m-%d") if args.get("deadline_after") else None
    before = datetime.strptime(args["deadline_before"], "%Y-%m-%d") if args.get("deadline_before") else None

    results, start, total = [], 0, 0
    try:
        async with httpx.AsyncClient(timeout=30) as http:
            while len(results) < limit and start < 1000:
                response = await http.post(GRANTS_GOV_SEARCH_URL, json={
                    "keyword": " ".join(args["keywords"]), "oppStatuses": status,
                    "rows": 100, "startRecordNum": start,
                })
                response.raise_for_status()
                body = response.json()
                if body.get("errorcode"):
                    raise RuntimeError(body.get("msg") or "Grants.gov returned an error")
                data = body.get("data") or {}
                total = data.get("hitCount", 0)
                hits = data.get("oppHits") or []
                for hit in hits:
                    agency = "%s %s" % (hit.get("agencyCode") or "", hit.get("agency") or "")
                    closes = _grants_date(hit.get("closeDate"))
                    if agencies and not any(a in agency.lower() for a in agencies):
                        continue
                    if after and closes and closes < after:
                        continue
                    if before and closes and closes > before:
                        continue
                    results.append({
                        "opportunity_id": hit.get("number"),
                        "title": html.unescape(hit.get("title") or ""),
                        "agency": hit.get("agency"),
                        "status": hit.get("oppStatus"),
                        "posted_date": hit.get("openDate"),
                        "close_date": hit.get("closeDate"),
                        "detail_url": "https://www.grants.gov/search-results-detail/%s" % hit.get("id"),
                    })
                start += 100
                if not hits or start >= total:
                    break
    except Exception as e:
        return [TextContent(type="text", text=f"Error searching grants.gov: {type(e).__name__}: {e}")]

    ignored = [k for k in ("eligibility", "funding_types", "funding_min", "funding_max") if args.get(k)]
    return [TextContent(type="text", text=json.dumps({
        "search_criteria": args,
        "total_matches": total,
        "results_found": len(results[:limit]),
        "filters_not_applied": ignored,
        "results": results[:limit],
    }, indent=2))]

async def _get_grant_details(args: Dict) -> List[TextContent]:
    opportunity_id = args["opportunity_id"]

    playwright, browser = await _get_browser_context()
    page = await browser.new_page()

    try:
        # Grant detail URL pattern
        detail_url = f"https://www.grants.gov/view-opportunity.html?oppId={opportunity_id}"
        await page.goto(detail_url, wait_until="networkidle", timeout=60000)
        await human_scroll(page, steps=5)

        # Extract all detail sections
        details = {"opportunity_id": opportunity_id}

        # Common sections on grants.gov detail page
        sections = {
            "synopsis": ["#synopsis", ".synopsis", "[data-section='synopsis']"],
            "eligibility": ["#eligibility", ".eligibility", "[data-section='eligibility']"],
            "application_info": ["#applicationInformation", ".application-info"],
            "contacts": ["#agencyContacts", ".contacts", "[data-section='contacts']"],
            "dates": ["#dates", ".dates", "[data-section='dates']"],
            "funding": ["#fundingInformation", ".funding", "[data-section='funding']"],
            "additional_info": ["#additionalInformation", ".additional-info"],
        }

        for section_name, selectors in sections.items():
            for sel in selectors:
                elem = await page.query_selector(sel)
                if elem:
                    details[section_name] = await elem.inner_text()
                    break

        # Find package download link
        package_link = await page.query_selector("a:has-text('Package'), a:has-text('Download'), a[href*='download']")
        if package_link:
            details["package_download_url"] = await package_link.get_attribute("href")

        await browser.close()
        await playwright.stop()

        return [TextContent(type="text", text=json.dumps(details, indent=2))]

    except Exception as e:
        await browser.close()
        await playwright.stop()
        return [TextContent(type="text", text=f"Error getting grant details: {str(e)}")]

async def _download_grant_package(args: Dict) -> List[TextContent]:
    opportunity_id = args["opportunity_id"]
    extract = args.get("extract", True)

    playwright, browser = await _get_browser_context()
    page = await browser.new_page()

    try:
        # Get download URL from detail page first
        detail_url = f"https://www.grants.gov/view-opportunity.html?oppId={opportunity_id}"
        await page.goto(detail_url, wait_until="networkidle", timeout=60000)

        package_link = await page.query_selector("a:has-text('Package'), a:has-text('Download'), a[href*='download']")
        if not package_link:
            # Try API endpoint
            api_url = f"https://www.grants.gov/grantsws/rest/opportunity/package/{opportunity_id}"
            await page.goto(api_url, wait_until="networkidle")

        download_url = await package_link.get_attribute("href") if package_link else None

        if not download_url:
            await browser.close()
            await playwright.stop()
            return [TextContent(type="text", text="Could not find package download link")]

        # Download the package
        download_path = GRANTS_DOWNLOAD_DIR / f"{opportunity_id}_package.zip"

        # Use browser to download
        async with page.expect_download() as download_info:
            await page.goto(download_url)
        download = await download_info.value
        await download.save_as(str(download_path))

        await browser.close()
        await playwright.stop()

        result = {"opportunity_id": opportunity_id, "download_path": str(download_path)}

        if extract and download_path.exists():
            extract_dir = GRANTS_DOWNLOAD_DIR / opportunity_id
            extract_dir.mkdir(exist_ok=True)

            with zipfile.ZipFile(download_path, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)

            # List extracted files
            files = []
            for f in extract_dir.rglob("*"):
                if f.is_file():
                    files.append({"path": str(f.relative_to(extract_dir)), "size": f.stat().st_size})

            result["extracted_to"] = str(extract_dir)
            result["files"] = files[:100]  # Limit

        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    except Exception as e:
        await browser.close()
        await playwright.stop()
        return [TextContent(type="text", text=f"Error downloading package: {str(e)}")]

async def _extract_requirements(args: Dict) -> List[TextContent]:
    package_path = Path(args["package_path"])

    if not package_path.exists():
        return [TextContent(type="text", text=f"Path not found: {package_path}")]

    # Parse all text files in the package
    requirements = {
        "package_path": str(package_path),
        "sections": [],
        "forms": [],
        "deadlines": [],
        "page_limits": {},
        "budget_requirements": {},
        "certifications": [],
        "submission_requirements": [],
        "evaluation_criteria": [],
        "required_documents": [],
    }

    # File type handlers
    text_extensions = {'.txt', '.rtf', '.md', '.xml', '.html', '.htm', '.json'}

    for file_path in package_path.rglob("*"):
        if not file_path.is_file():
            continue

        if file_path.suffix.lower() == '.pdf':
            # PDF processing would need PyMuPDF or pdfplumber
            requirements["sections"].append({
                "file": str(file_path.relative_to(package_path)),
                "type": "pdf",
                "note": "PDF - manual review recommended or use pdfplumber"
            })
        elif file_path.suffix.lower() in text_extensions:
            try:
                text = file_path.read_text(encoding='utf-8', errors='ignore')
                # Extract key information
                _parse_requirement_text(text, requirements, str(file_path.relative_to(package_path)))
            except Exception:
                pass
        elif file_path.suffix.lower() in {'.doc', '.docx'}:
            requirements["sections"].append({
                "file": str(file_path.relative_to(package_path)),
                "type": "word",
                "note": "Word doc - manual review or use python-docx"
            })

    # Save parsed requirements
    output_path = package_path.parent / f"{package_path.name}_requirements.json"
    output_path.write_text(json.dumps(requirements, indent=2))

    return [TextContent(type="text", text=json.dumps({
        "parsed_requirements": requirements,
        "saved_to": str(output_path),
    }, indent=2))]

def _parse_requirement_text(text: str, requirements: Dict, filename: str):
    """Parse text for common grant requirement patterns"""
    text_lower = text.lower()

    # Page limits
    page_limit_matches = re.findall(r'page limit[:\s]*(\d+)', text_lower)
    if page_limit_matches:
        requirements["page_limits"][filename] = [int(x) for x in page_limit_matches]

    # Deadlines
    deadline_matches = re.findall(r'deadline[:\s]*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})', text_lower)
    if deadline_matches:
        requirements["deadlines"].extend(deadline_matches)

    # Budget categories
    budget_matches = re.findall(r'(personnel|fringe|travel|equipment|supplies|contractual|other|indirect).*?\$?(\d[\d,]*)', text_lower)
    for cat, amt in budget_matches:
        requirements["budget_requirements"][cat] = amt

    # Required documents
    doc_keywords = ['biosketch', 'cv', 'resume', 'letter of support', 'letter of commitment',
                   'data management plan', 'sustainability plan', 'evaluation plan',
                   'dissemination plan', 'inclusion plan', 'authentication']
    for kw in doc_keywords:
        if kw in text_lower:
            requirements["required_documents"].append({"keyword": kw, "context_file": filename})

    # Evaluation criteria
    eval_keywords = ['significance', 'innovation', 'approach', 'investigator', 'environment',
                    'merit review', 'review criteria', 'scoring']
    for kw in eval_keywords:
        if kw in text_lower:
            requirements["evaluation_criteria"].append({"criterion": kw, "context_file": filename})

    # Certifications
    cert_keywords = ['certification', 'assurance', 'compliance', 'lobbying', 'debarment',
                    'drug-free', 'delinquent federal debt', 'copyright', 'human subjects',
                    'animal welfare', 'biosafety']
    for kw in cert_keywords:
        if kw in text_lower:
            requirements["certifications"].append({"type": kw, "context_file": filename})

async def _fill_standard_form(args: Dict) -> List[TextContent]:
    """Fill standard federal forms using PDF form filling"""
    form_type = args["form_type"]
    form_path = Path(args["form_path"])
    output_path = Path(args["output_path"])
    data = args["applicant_data"]

    if not form_path.exists():
        return [TextContent(type="text", text=f"Form template not found: {form_path}")]

    try:
        import fitz  # PyMuPDF
    except ImportError:
        return [TextContent(type="text", text="PyMuPDF required: pip install pymupdf")]

    doc = fitz.open(str(form_path))

    # Field mappings for common forms
    field_mappings = {
        "SF-424": {
            "legal_name": ["Applicant Legal Name", "Applicant.Name", "LegalName"],
            "dba_name": ["Applicant DBA Name", "DBA"],
            "uei": ["UEI", "UEI Number", "UniqueEntityID"],
            "ein": ["EIN/TIN", "EmployerID", "TaxID"],
            "address_street": ["Street1", "Address.Street1"],
            "address_city": ["City", "Address.City"],
            "address_state": ["State", "Address.State"],
            "address_zip": ["Zip", "ZipCode", "Address.Zip"],
            "contact_name": ["Contact.Name", "ProjectDirector"],
            "contact_phone": ["Contact.Phone", "Phone"],
            "contact_email": ["Contact.Email", "Email"],
            "congressional_district": ["CongressionalDistrict", "District"],
            "project_title": ["ProjectTitle", "Title"],
            "project_description": ["ProjectDescription", "Description"],
            "funding_requested": ["FundingRequested", "FederalFunding", "TotalFunding"],
            "project_start_date": ["StartDate", "ProjectStart"],
            "project_end_date": ["EndDate", "ProjectEnd"],
        },
        "SF-424A": {
            # Budget form fields
        },
        "SF-424B": {
            # Assurances form
        },
    }

    mapping = field_mappings.get(form_type, {})

    for page in doc:
        for widget in page.widgets():
            if not widget.field_name:
                continue

            # Find matching data
            for data_key, field_names in mapping.items():
                if any(fn.lower() in widget.field_name.lower() for fn in field_names):
                    value = _get_nested_value(data, data_key)
                    if value:
                        widget.field_value = str(value)
                        widget.update()
                    break

    doc.save(str(output_path))
    doc.close()

    return [TextContent(type="text", text=json.dumps({
        "form_type": form_type,
        "input": str(form_path),
        "output": str(output_path),
        "fields_filled": list(mapping.keys()),
    }, indent=2))]

def _get_nested_value(data: Dict, key: str):
    """Get nested value from dict using dot notation"""
    keys = key.split(".")
    value = data
    for k in keys:
        if isinstance(value, dict):
            value = value.get(k)
        else:
            return None
    return value

async def _track_grant_application(args: Dict) -> List[TextContent]:
    action = args["action"]

    if action == "log":
        entry = {
            "opportunity_id": args.get("opportunity_id", ""),
            "opportunity_title": args.get("opportunity_title", ""),
            "agency": args.get("agency", ""),
            "status": args.get("status", "researching"),
            "deadline": args.get("deadline", ""),
            "submission_date": args.get("submission_date", ""),
            "award_amount": args.get("award_amount", 0),
            "notes": args.get("notes", ""),
            "documents_prepared": args.get("documents_prepared", []),
            "created_at": datetime.now().isoformat(),
        }
        grant_applications.append(entry)
        return [TextContent(type="text", text=json.dumps({"logged": entry}, indent=2))]

    elif action == "update":
        for entry in grant_applications:
            if entry.get("opportunity_id") == args.get("opportunity_id"):
                for key in ["status", "submission_date", "award_amount", "notes", "documents_prepared"]:
                    if args.get(key) is not None:
                        entry[key] = args[key]
                return [TextContent(type="text", text=json.dumps({"updated": entry}, indent=2))]
        return [TextContent(type="text", text="Grant application not found")]

    elif action == "list":
        return [TextContent(type="text", text=json.dumps({"applications": grant_applications}, indent=2))]

    elif action == "stats":
        total = len(grant_applications)
        by_status = {}
        total_requested = 0
        total_awarded = 0
        for app in grant_applications:
            s = app.get("status", "unknown")
            by_status[s] = by_status.get(s, 0) + 1
            if app.get("award_amount"):
                total_requested += app.get("award_amount", 0)
                if app.get("status") == "awarded":
                    total_awarded += app.get("award_amount", 0)
        return [TextContent(type="text", text=json.dumps({
            "total": total,
            "by_status": by_status,
            "total_funding_requested": total_requested,
            "total_funding_awarded": total_awarded,
        }, indent=2))]

    elif action == "deadlines":
        upcoming = []
        for app in grant_applications:
            if app.get("deadline") and app.get("status") not in ["awarded", "rejected", "withdrawn"]:
                try:
                    deadline = datetime.strptime(app["deadline"], "%Y-%m-%d")
                    days_left = (deadline - datetime.now()).days
                    if days_left >= 0:
                        upcoming.append({
                            "opportunity_id": app["opportunity_id"],
                            "title": app["opportunity_title"],
                            "deadline": app["deadline"],
                            "days_left": days_left,
                            "status": app["status"],
                        })
                except Exception:
                    pass
        upcoming.sort(key=lambda x: x["days_left"])
        return [TextContent(type="text", text=json.dumps({"upcoming_deadlines": upcoming}, indent=2))]

    return [TextContent(type="text", text="Unknown action")]

async def _generate_narrative_outline(args: Dict) -> List[TextContent]:
    opportunity_id = args["opportunity_id"]
    requirements = args["requirements"]
    project_concept = args["project_concept"]
    team_expertise = args.get("team_expertise", "")
    preliminary_data = args.get("preliminary_data", "")

    # Extract key requirements
    page_limits = requirements.get("page_limits", {})
    required_docs = requirements.get("required_documents", [])
    eval_criteria = requirements.get("evaluation_criteria", [])
    certifications = requirements.get("certifications", [])
    budget_reqs = requirements.get("budget_requirements", {})

    # Standard grant narrative structure
    outline = {
        "opportunity_id": opportunity_id,
        "sections": [
            {
                "section": "Cover Page / SF-424",
                "page_limit": "1 page",
                "content": "Standard form - auto-filled via fill_standard_form",
            },
            {
                "section": "Project Summary / Abstract",
                "page_limit": "1 page (typically)",
                "content": f"Concise summary of {project_concept}. Include: problem, objectives, methodology, expected outcomes, broader impacts.",
            },
            {
                "section": "Project Narrative",
                "subsections": [
                    {
                        "title": "Significance / Problem Statement",
                        "content": "Describe the critical problem/need. Why is this important now? What gap does it fill?",
                        "page_estimate": "2-3 pages",
                    },
                    {
                        "title": "Innovation",
                        "content": "How does your approach differ from existing solutions? Novel methods, technologies, or perspectives.",
                        "page_estimate": "1-2 pages",
                    },
                    {
                        "title": "Approach / Methodology",
                        "content": f"Detailed work plan: {project_concept}. Include milestones, timeline, risk mitigation.",
                        "page_estimate": "4-6 pages",
                    },
                    {
                        "title": "Team / Investigator Qualifications",
                        "content": f"Key personnel: {team_expertise}. Highlight relevant expertise, track record, complementary skills.",
                        "page_estimate": "1-2 pages",
                    },
                    {
                        "title": "Environment / Resources",
                        "content": "Institutional support, facilities, equipment, collaborations, data access.",
                        "page_estimate": "1 page",
                    },
                ],
            },
            {
                "section": "Budget & Budget Justification",
                "page_limit": "SF-424A + 2-3 pages narrative",
                "content": "Detailed budget by category with justification for each line item.",
                "categories": list(budget_reqs.keys()) if budget_reqs else ["Personnel", "Fringe", "Travel", "Equipment", "Supplies", "Contractual", "Other", "Indirect Costs"],
            },
            {
                "section": "Required Documents",
                "documents": [d["keyword"] for d in required_docs] if required_docs else [
                    "Biosketches (all key personnel)",
                    "Current & Pending Support",
                    "Letters of Support / Commitment",
                    "Data Management Plan",
                    "Sustainability Plan (if required)",
                ],
            },
            {
                "section": "Certifications & Assurances",
                "items": [c["type"] for c in certifications] if certifications else [
                    "SF-424B Assurances",
                    "Lobbying Certification (SF-LLL)",
                    "Debarment/Suspension Certification",
                    "Drug-Free Workplace",
                    "Human Subjects / Animal Welfare (if applicable)",
                ],
            },
        ],
        "evaluation_criteria_mapping": [
            {"criterion": ec["criterion"], "address_in_section": "Project Narrative"} for ec in eval_criteria
        ] if eval_criteria else [
            {"criterion": "Significance", "address_in_section": "Significance / Problem Statement"},
            {"criterion": "Innovation", "address_in_section": "Innovation"},
            {"criterion": "Approach", "address_in_section": "Approach / Methodology"},
            {"criterion": "Investigator", "address_in_section": "Team / Investigator Qualifications"},
            {"criterion": "Environment", "address_in_section": "Environment / Resources"},
        ],
        "preliminary_data_integration": f"Incorporate: {preliminary_data}" if preliminary_data else "Add preliminary data to strengthen Significance and Approach sections",
    }

    return [TextContent(type="text", text=json.dumps(outline, indent=2))]

import random

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())

if __name__ == "__main__":
    asyncio.run(main())