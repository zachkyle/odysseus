"""
grant_hunter_server.py

MCP Server for grant hunting automation:
- Search grants.gov with filters
- Get grant opportunity details
- Download application packages
- Extract requirements checklists
- Auto-fill standard forms (SF-424, etc.)
- Track grant applications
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
BROWSER_PROFILE_DIR = os.environ.get("ODYSSEUS_BROWSER_PROFILE", "/home/opc/odysseus/data/browser-profile")
GRANTS_DOWNLOAD_DIR = Path(os.environ.get("GRANTS_DOWNLOAD_DIR", "/home/opc/odysseus/data/grants"))

GRANTS_DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Grant application tracking
grant_applications: List[Dict] = []

@server.list_tools()
async def list_tools() -> List[Tool]:
    return [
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
        if name == "search_grants_gov":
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
    """Create a persistent browser context with stealth settings"""
    try:
        from playwright.async_api import async_playwright
        from playwright_stealth import stealth_async
    except ImportError:
        raise RuntimeError("playwright and playwright-stealth required. Install: pip install playwright playwright-stealth && playwright install chromium")

    playwright = await async_playwright().start()
    browser = await playwright.chromium.launch_persistent_context(
        user_data_dir=BROWSER_PROFILE_DIR,
        headless=False,
        args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-features=IsolateOrigins,site-per-process",
            "--disable-web-security",
        ],
        user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        viewport={"width": 1366, "height": 768},
        locale="en-US",
        timezone_id="America/Los_Angeles",
        accept_downloads=True,
    )
    return playwright, browser

async def human_scroll(page, direction="down", steps=3):
    for _ in range(steps):
        if direction == "down":
            await page.mouse.wheel(0, random.randint(300, 800))
        else:
            await page.mouse.wheel(0, random.randint(-800, -300))
        await asyncio.sleep(random.uniform(0.3, 0.8))

# ============================================================
# GRANTS.GOV SEARCH
# ============================================================

async def _search_grants_gov(args: Dict) -> List[TextContent]:
    keywords = args["keywords"]
    agencies = args.get("agencies", [])
    eligibility = args.get("eligibility", [])
    funding_types = args.get("funding_types", [])
    deadline_after = args.get("deadline_after")
    deadline_before = args.get("deadline_before")
    funding_min = args.get("funding_min")
    funding_max = args.get("funding_max")
    opportunity_status = args.get("opportunity_status", "Posted")
    limit = args.get("limit", 50)

    playwright, browser = await _get_browser_context()
    page = await browser.new_page()
    await stealth_async(page)

    try:
        # Go to grants.gov search
        await page.goto("https://www.grants.gov/search-grants.html", wait_until="networkidle", timeout=60000)
        await human_scroll(page)

        # Fill keyword search
        keyword_input = await page.query_selector("input[name='keyword'], input[id*='keyword'], input[placeholder*='keyword']")
        if keyword_input:
            await human_type(page, "input[name='keyword'], input[id*='keyword'], input[placeholder*='keyword']", " ".join(keywords))

        # Apply filters via UI (simplified - would need more robust implementation)
        # Note: grants.gov has complex AJAX filtering; this is a starting point

        # Click search
        search_btn = await page.query_selector("button:has-text('Search'), input[type='submit'][value*='Search']")
        if search_btn:
            await human_click(page, "button:has-text('Search'), input[type='submit'][value*='Search']")
            await page.wait_for_load_state("networkidle", timeout=60000)

        # Wait for results table
        await page.wait_for_selector("table, .results-table, [data-testid='results-table']", timeout=30000)

        # Extract results
        results = []
        rows = await page.query_selector_all("tbody tr, .result-row, [data-testid='result-row']")

        for row in rows[:limit]:
            try:
                cells = await row.query_selector_all("td")
                if len(cells) < 4:
                    continue

                # Typical grants.gov columns: Opportunity ID, Title, Agency, Status, Posted Date, Close Date, Amount
                opp_id = await cells[0].inner_text()
                title = await cells[1].inner_text()
                agency = await cells[2].inner_text()
                status = await cells[3].inner_text() if len(cells) > 3 else ""

                # Get detail link
                detail_link = await cells[1].query_selector("a")
                detail_url = await detail_link.get_attribute("href") if detail_link else ""

                # Extract more data from additional cells if available
                posted_date = await cells[4].inner_text() if len(cells) > 4 else ""
                close_date = await cells[5].inner_text() if len(cells) > 5 else ""
                amount = await cells[6].inner_text() if len(cells) > 6 else ""

                # Filter by criteria
                if deadline_after and close_date:
                    try:
                        close_dt = datetime.strptime(close_date.strip(), "%m/%d/%Y")
                        if close_dt < datetime.strptime(deadline_after, "%Y-%m-%d"):
                            continue
                    except Exception:
                        pass

                if deadline_before and close_date:
                    try:
                        close_dt = datetime.strptime(close_date.strip(), "%m/%d/%Y")
                        if close_dt > datetime.strptime(deadline_before, "%Y-%m-%d"):
                            continue
                    except Exception:
                        pass

                if agencies and not any(a.lower() in agency.lower() for a in agencies):
                    continue

                results.append({
                    "opportunity_id": opp_id.strip(),
                    "title": title.strip(),
                    "agency": agency.strip(),
                    "status": status.strip(),
                    "posted_date": posted_date.strip(),
                    "close_date": close_date.strip(),
                    "amount": amount.strip(),
                    "detail_url": detail_url if detail_url.startswith("http") else f"https://www.grants.gov{detail_url}",
                })
            except Exception:
                continue

        # Try pagination
        for page_num in range(2, 6):  # Max 5 pages
            next_btn = await page.query_selector("a:has-text('Next'), button:has-text('Next'), [aria-label='Next page']")
            if not next_btn or not await next_btn.is_enabled():
                break
            await human_click(page, "a:has-text('Next'), button:has-text('Next'), [aria-label='Next page']")
            await page.wait_for_load_state("networkidle")
            await human_scroll(page)

            rows = await page.query_selector_all("tbody tr, .result-row, [data-testid='result-row']")
            for row in rows[:limit - len(results)]:
                # ... same extraction logic
                pass

        await browser.close()
        await playwright.stop()

        return [TextContent(type="text", text=json.dumps({
            "search_criteria": args,
            "results_found": len(results),
            "results": results[:limit],
        }, indent=2))]

    except Exception as e:
        await browser.close()
        await playwright.stop()
        return [TextContent(type="text", text=f"Error searching grants.gov: {str(e)}")]

async def _get_grant_details(args: Dict) -> List[TextContent]:
    opportunity_id = args["opportunity_id"]

    playwright, browser = await _get_browser_context()
    page = await browser.new_page()
    await stealth_async(page)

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
    await stealth_async(page)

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