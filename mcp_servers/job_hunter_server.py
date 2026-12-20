"""
job_hunter_server.py

MCP Server for job hunting automation:
- Scan company career pages for open positions
- Apply to jobs (form filling)
- Find hiring managers on LinkedIn
- Send connection requests/messages
- Track applications
"""

import asyncio
import json
import os
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

server = Server("job-hunter")

# Configuration
BROWSER_PROFILE_DIR = os.path.join(
    os.environ.get("ODYSSEUS_BROWSER_PROFILE", "/home/opc/odysseus/data/browser-profile"), "job-hunter")
BROWSER_EXECUTABLE = os.environ.get("ODYSSEUS_BROWSER_EXECUTABLE", "/opt/google/chrome/chrome")
PLAYWRIGHT_BROWSERS_PATH = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "/home/opc/odysseus/data/local/playwright-mcp-cache/browsers")

# Store application state
application_log: List[Dict] = []

@server.list_tools()
async def list_tools() -> List[Tool]:
    return [
        Tool(
            name="scan_company_careers",
            description="List a company's open jobs from its careers page, filtered by role keywords and location. Uses public Greenhouse, Lever and Ashby feeds when available. Search only.",
            inputSchema={
                "type": "object",
                "properties": {
                    "company_url": {"type": "string", "description": "Company careers page URL (e.g., https://careers.stripe.com)"},
                    "keywords": {"type": "array", "items": {"type": "string"}, "description": "Role keywords to match (e.g., ['software engineer', 'backend'])"},
                    "locations": {"type": "array", "items": {"type": "string"}, "description": "Preferred locations (e.g., ['San Francisco', 'Remote'])"},
                    "max_pages": {"type": "integer", "description": "Maximum pages to scan", "default": 5},
                },
                "required": ["company_url"],
            },
        ),
        Tool(
            name="apply_to_job",
            description="Fill and submit a job application form using profile data",
            inputSchema={
                "type": "object",
                "properties": {
                    "job_url": {"type": "string", "description": "Direct URL to the job posting/application"},
                    "profile_data": {
                        "type": "object",
                        "description": "Applicant profile data",
                        "properties": {
                            "full_name": {"type": "string"},
                            "email": {"type": "string"},
                            "phone": {"type": "string"},
                            "linkedin": {"type": "string"},
                            "github": {"type": "string"},
                            "portfolio": {"type": "string"},
                            "resume_path": {"type": "string", "description": "Path to resume PDF"},
                            "cover_letter": {"type": "string"},
                            "experience_years": {"type": "integer"},
                            "skills": {"type": "array", "items": {"type": "string"}},
                            "salary_expectation": {"type": "string"},
                            "visa_status": {"type": "string"},
                            "notice_period": {"type": "string"},
                        },
                        "required": ["full_name", "email", "phone"],
                    },
                    "dry_run": {"type": "boolean", "description": "If true, only fill form but don't submit", "default": True},
                },
                "required": ["job_url", "profile_data"],
            },
        ),
        Tool(
            name="find_hiring_managers",
            description="Search LinkedIn for hiring managers/recruiters for a specific role at a company",
            inputSchema={
                "type": "object",
                "properties": {
                    "company_name": {"type": "string", "description": "Company name (e.g., 'Stripe')"},
                    "role_title": {"type": "string", "description": "Role title (e.g., 'Software Engineer')"},
                    "keywords": {"type": "array", "items": {"type": "string"}, "description": "Additional keywords (e.g., ['hiring', 'recruiter', 'talent acquisition'])"},
                    "max_results": {"type": "integer", "description": "Maximum profiles to return", "default": 10},
                },
                "required": ["company_name", "role_title"],
            },
        ),
        Tool(
            name="send_linkedin_message",
            description="Send a connection request with note or message to a LinkedIn profile",
            inputSchema={
                "type": "object",
                "properties": {
                    "profile_url": {"type": "string", "description": "LinkedIn profile URL"},
                    "message": {"type": "string", "description": "Message to send (if already connected)"},
                    "connection_note": {"type": "string", "description": "Note for connection request (max 300 chars)"},
                    "dry_run": {"type": "boolean", "description": "If true, only prepare but don't send", "default": True},
                },
                "required": ["profile_url"],
            },
        ),
        Tool(
            name="track_application",
            description="Log and track job application status",
            inputSchema={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["log", "update", "list", "stats"], "description": "Action to perform"},
                    "company": {"type": "string"},
                    "role": {"type": "string"},
                    "job_url": {"type": "string"},
                    "status": {"type": "string", "enum": ["applied", "screening", "interview", "offer", "rejected", "withdrawn"]},
                    "date_applied": {"type": "string", "description": "ISO date (YYYY-MM-DD)"},
                    "notes": {"type": "string"},
                    "follow_up_date": {"type": "string", "description": "ISO date for follow-up reminder"},
                },
                "required": ["action"],
            },
        ),
        Tool(
            name="generate_outreach_message",
            description="Generate personalized outreach message for hiring manager",
            inputSchema={
                "type": "object",
                "properties": {
                    "company_name": {"type": "string"},
                    "role_title": {"type": "string"},
                    "hiring_manager_name": {"type": "string"},
                    "hiring_manager_role": {"type": "string"},
                    "your_background": {"type": "string", "description": "Your relevant experience summary"},
                    "why_interested": {"type": "string", "description": "Why you're interested in this company/role"},
                    "tone": {"type": "string", "enum": ["professional", "casual", "enthusiastic"], "default": "professional"},
                },
                "required": ["company_name", "role_title", "your_background"],
            },
        ),
    ]

@server.call_tool()
async def call_tool(name: str, arguments: Dict[str, Any]) -> List[TextContent]:
    try:
        if name == "scan_company_careers":
            return await _scan_company_careers(arguments)
        elif name == "apply_to_job":
            return await _apply_to_job(arguments)
        elif name == "find_hiring_managers":
            return await _find_hiring_managers(arguments)
        elif name == "send_linkedin_message":
            return await _send_linkedin_message(arguments)
        elif name == "track_application":
            return await _track_application(arguments)
        elif name == "generate_outreach_message":
            return await _generate_outreach_message(arguments)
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
        )
    except Exception:
        await playwright.stop()
        raise
    return playwright, browser

async def human_type(page, selector: str, text: str, delay_range=(50, 150)):
    """Type with human-like delays"""
    await page.click(selector)
    await page.keyboard.press("Control+A")
    for char in text:
        await page.keyboard.type(char)
        await asyncio.sleep(random.uniform(*delay_range) / 1000)

async def human_click(page, selector: str):
    """Click with human-like mouse movement"""
    await page.hover(selector)
    await asyncio.sleep(random.uniform(0.1, 0.3))
    await page.click(selector)
    await asyncio.sleep(random.uniform(0.2, 0.5))

async def human_scroll(page, direction="down", steps=3):
    """Scroll like a human"""
    for _ in range(steps):
        if direction == "down":
            await page.mouse.wheel(0, random.randint(300, 800))
        else:
            await page.mouse.wheel(0, random.randint(-800, -300))
        await asyncio.sleep(random.uniform(0.3, 0.8))

# ============================================================
# TOOL IMPLEMENTATIONS
# ============================================================

async def _scan_company_careers(args: Dict) -> List[TextContent]:
    company_url = args["company_url"]
    keywords = args.get("keywords", [])
    locations = args.get("locations", [])
    max_pages = args.get("max_pages", 5)

    # Public job-board feeds give exact titles, places and dates, with no browser.
    from mcp_servers import job_feeds
    feed = await job_feeds.search(company_url, keywords, locations)
    if feed is not None:
        return [TextContent(type="text", text=json.dumps(feed, indent=2))]

    playwright, browser = await _get_browser_context()
    page = await browser.new_page()

    try:
        await page.goto(company_url, wait_until="networkidle", timeout=60000)
        await human_scroll(page)

        # This is a generic scraper - in practice you'd customize per site
        jobs = []
        for page_num in range(max_pages):
            # Wait for job listings to load
            await page.wait_for_load_state("networkidle")

            # Generic selectors - would need customization per ATS (Greenhouse, Lever, Workday, etc.)
            job_cards = await page.query_selector_all(
                "a[href*='job'], a[href*='career'], a[href*='position'], "
                "[data-testid*='job'], [class*='job-card'], [class*='position-card']"
            )

            for card in job_cards[:20]:  # Limit per page
                try:
                    text = await card.inner_text()
                    href = await card.get_attribute("href")

                    if not href or not text.strip():
                        continue

                    # Filter by keywords
                    text_lower = text.lower()
                    if keywords and not any(kw.lower() in text_lower for kw in keywords):
                        continue

                    # Filter by locations
                    if locations and not any(loc.lower() in text_lower for loc in locations):
                        continue

                    # Make absolute URL
                    if href.startswith("/"):
                        from urllib.parse import urljoin
                        href = urljoin(company_url, href)

                    jobs.append({
                        "title": text.strip()[:200],
                        "url": href,
                        "snippet": text.strip()[:500],
                    })
                except Exception:
                    continue

            # Try to find next page
            next_selectors = [
                "a[aria-label='Next']", "a:has-text('Next')", "button:has-text('Next')",
                "[aria-label='Next page']", "a[rel='next']"
            ]
            next_found = False
            for sel in next_selectors:
                next_btn = await page.query_selector(sel)
                if next_btn and await next_btn.is_enabled():
                    await human_click(page, sel)
                    await page.wait_for_load_state("networkidle")
                    next_found = True
                    break

            if not next_found:
                break

        # Deduplicate
        seen = set()
        unique_jobs = []
        for job in jobs:
            if job["url"] not in seen:
                seen.add(job["url"])
                unique_jobs.append(job)

        await browser.close()
        await playwright.stop()

        return [TextContent(type="text", text=json.dumps({
            "company_url": company_url,
            "source": "page scan",
            "note": "No public job feed found. These are links from the page and may not all be jobs.",
            "jobs_found": len(unique_jobs),
            "jobs": unique_jobs[:50],  # Limit response size
        }, indent=2))]

    except Exception as e:
        await browser.close()
        await playwright.stop()
        return [TextContent(type="text", text=f"Error scanning {company_url}: {str(e)}")]

async def _apply_to_job(args: Dict) -> List[TextContent]:
    job_url = args["job_url"]
    profile = args["profile_data"]
    dry_run = args.get("dry_run", True)

    playwright, browser = await _get_browser_context()
    page = await browser.new_page()

    try:
        await page.goto(job_url, wait_until="networkidle", timeout=60000)
        await human_scroll(page)

        # Common form field mappings
        field_mapping = {
            "full_name": ["input[name*='name']", "input[id*='name']", "input[placeholder*='name']"],
            "email": ["input[type='email']", "input[name*='email']", "input[id*='email']"],
            "phone": ["input[type='tel']", "input[name*='phone']", "input[id*='phone']"],
            "linkedin": ["input[name*='linkedin']", "input[id*='linkedin']", "input[placeholder*='linkedin']"],
            "github": ["input[name*='github']", "input[id*='github']", "input[placeholder*='github']"],
            "portfolio": ["input[name*='portfolio']", "input[id*='portfolio']", "input[name*='website']"],
            "cover_letter": ["textarea[name*='cover']", "textarea[id*='cover']", "textarea[name*='message']"],
            "salary_expectation": ["input[name*='salary']", "input[id*='salary']", "input[name*='compensation']"],
        }

        filled_fields = []
        for field, selectors in field_mapping.items():
            value = profile.get(field)
            if not value:
                continue

            for selector in selectors:
                try:
                    element = await page.query_selector(selector)
                    if element and await element.is_visible():
                        await human_type(page, selector, str(value))
                        filled_fields.append(field)
                        break
                except Exception:
                    continue

        # Handle file upload (resume)
        if profile.get("resume_path"):
            resume_path = profile["resume_path"]
            if os.path.exists(resume_path):
                file_inputs = await page.query_selector_all("input[type='file']")
                for file_input in file_inputs:
                    try:
                        await file_input.set_input_files(resume_path)
                        filled_fields.append("resume")
                        break
                    except Exception:
                        continue

        # Check for submit button
        submit_selectors = [
            "button[type='submit']", "input[type='submit']",
            "button:has-text('Submit')", "button:has-text('Apply')",
            "button:has-text('Send application')"
        ]

        submit_found = False
        for selector in submit_selectors:
            btn = await page.query_selector(selector)
            if btn and await btn.is_visible() and await btn.is_enabled():
                submit_found = True
                if not dry_run:
                    await human_click(page, selector)
                    await page.wait_for_load_state("networkidle", timeout=30000)
                break

        await browser.close()
        await playwright.stop()

        result = {
            "job_url": job_url,
            "filled_fields": filled_fields,
            "submit_button_found": submit_found,
            "submitted": not dry_run and submit_found,
            "dry_run": dry_run,
        }

        # Log application
        application_log.append({
            "company": "Unknown",  # Would extract from page
            "role": "Unknown",
            "job_url": job_url,
            "status": "applied" if (not dry_run and submit_found) else "draft",
            "date_applied": __import__("datetime").datetime.now().strftime("%Y-%m-%d"),
            "filled_fields": filled_fields,
        })

        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    except Exception as e:
        await browser.close()
        await playwright.stop()
        return [TextContent(type="text", text=f"Error applying to {job_url}: {str(e)}")]

async def _find_hiring_managers(args: Dict) -> List[TextContent]:
    company_name = args["company_name"]
    role_title = args["role_title"]
    keywords = args.get("keywords", ["hiring", "recruiter", "talent acquisition", "hiring manager"])
    max_results = args.get("max_results", 10)

    playwright, browser = await _get_browser_context()
    page = await browser.new_page()

    try:
        # LinkedIn search URL
        search_terms = f"{company_name} {role_title} {' '.join(keywords)}"
        search_url = f"https://www.linkedin.com/search/results/people/?keywords={__import__('urllib.parse').quote(search_terms)}"

        await page.goto(search_url, wait_until="networkidle", timeout=60000)
        await human_scroll(page, steps=5)

        profiles = []
        profile_cards = await page.query_selector_all(
            "div[data-view-name='search-entity-result-universal-template'], "
            "li.reusable-search__result-container, "
            ".entity-result"
        )

        for card in profile_cards[:max_results]:
            try:
                # Extract name
                name_elem = await card.query_selector(
                    "span.entity-result__title-text a, "
                    "a.app-aware-link span[aria-hidden='true'], "
                    ".entity-result__title-text a"
                )
                name = await name_elem.inner_text() if name_elem else "Unknown"

                # Extract profile URL
                link_elem = await card.query_selector("a.app-aware-link[href*='/in/']")
                profile_url = await link_elem.get_attribute("href") if link_elem else ""

                # Extract headline/role
                headline_elem = await card.query_selector(
                    "div.entity-result__primary-subtitle, "
                    ".entity-result__summary"
                )
                headline = await headline_elem.inner_text() if headline_elem else ""

                # Extract location
                location_elem = await card.query_selector(".entity-result__secondary-subtitle")
                location = await location_elem.inner_text() if location_elem else ""

                if profile_url and "/in/" in profile_url:
                    profiles.append({
                        "name": name.strip(),
                        "headline": headline.strip(),
                        "location": location.strip(),
                        "profile_url": profile_url.split("?")[0],  # Clean URL
                    })
            except Exception:
                continue

        await browser.close()
        await playwright.stop()

        return [TextContent(type="text", text=json.dumps({
            "company": company_name,
            "role_searched": role_title,
            "profiles_found": len(profiles),
            "profiles": profiles,
        }, indent=2))]

    except Exception as e:
        await browser.close()
        await playwright.stop()
        return [TextContent(type="text", text=f"Error searching LinkedIn: {str(e)}")]

async def _send_linkedin_message(args: Dict) -> List[TextContent]:
    profile_url = args["profile_url"]
    message = args.get("message", "")
    connection_note = args.get("connection_note", "")
    dry_run = args.get("dry_run", True)

    playwright, browser = await _get_browser_context()
    page = await browser.new_page()

    try:
        await page.goto(profile_url, wait_until="networkidle", timeout=60000)
        await human_scroll(page)

        # Check if already connected
        connect_btn = await page.query_selector(
            "button:has-text('Connect'), "
            "button[aria-label*='Connect'], "
            ".pvs-profile-actions button:has-text('Connect')"
        )

        result = {"profile_url": profile_url, "action": "", "sent": False, "dry_run": dry_run}

        if connect_btn and await connect_btn.is_visible():
            # Not connected - send connection request
            result["action"] = "connection_request"
            if not dry_run:
                await human_click(page, "button:has-text('Connect')")
                await asyncio.sleep(1)

                # Add note
                if connection_note:
                    add_note_btn = await page.query_selector("button:has-text('Add a note')")
                    if add_note_btn:
                        await human_click(page, "button:has-text('Add a note')")
                        await asyncio.sleep(0.5)
                        note_textarea = await page.query_selector("textarea[name='message'], textarea[id*='note']")
                        if note_textarea:
                            await human_type(page, "textarea[name='message'], textarea[id*='note']", connection_note)

                send_btn = await page.query_selector("button:has-text('Send'), button[aria-label='Send now']")
                if send_btn:
                    await human_click(page, "button:has-text('Send'), button[aria-label='Send now']")
                    result["sent"] = True
        else:
            # Already connected - send message
            result["action"] = "message"
            message_btn = await page.query_selector(
                "button:has-text('Message'), "
                "button[aria-label*='Message'], "
                ".pvs-profile-actions button:has-text('Message')"
            )
            if message_btn and message and not dry_run:
                await human_click(page, "button:has-text('Message')")
                await asyncio.sleep(1)
                msg_textarea = await page.query_selector("div[role='textbox'], textarea")
                if msg_textarea:
                    await human_type(page, "div[role='textbox'], textarea", message)
                    send_btn = await page.query_selector("button:has-text('Send')")
                    if send_btn:
                        await human_click(page, "button:has-text('Send')")
                        result["sent"] = True

        await browser.close()
        await playwright.stop()
        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    except Exception as e:
        await browser.close()
        await playwright.stop()
        return [TextContent(type="text", text=f"Error messaging {profile_url}: {str(e)}")]

async def _track_application(args: Dict) -> List[TextContent]:
    action = args["action"]

    if action == "log":
        entry = {
            "company": args.get("company", ""),
            "role": args.get("role", ""),
            "job_url": args.get("job_url", ""),
            "status": args.get("status", "applied"),
            "date_applied": args.get("date_applied", __import__("datetime").datetime.now().strftime("%Y-%m-%d")),
            "notes": args.get("notes", ""),
            "follow_up_date": args.get("follow_up_date", ""),
            "id": len(application_log) + 1,
        }
        application_log.append(entry)
        return [TextContent(type="text", text=json.dumps({"logged": entry}, indent=2))]

    elif action == "update":
        # Find by company+role or job_url
        for entry in application_log:
            if (entry.get("company") == args.get("company") and entry.get("role") == args.get("role")) or \
               entry.get("job_url") == args.get("job_url"):
                if args.get("status"):
                    entry["status"] = args["status"]
                if args.get("notes"):
                    entry["notes"] = args["notes"]
                if args.get("follow_up_date"):
                    entry["follow_up_date"] = args["follow_up_date"]
                return [TextContent(type="text", text=json.dumps({"updated": entry}, indent=2))]
        return [TextContent(type="text", text="Application not found")]

    elif action == "list":
        return [TextContent(type="text", text=json.dumps({"applications": application_log}, indent=2))]

    elif action == "stats":
        total = len(application_log)
        by_status = {}
        for app in application_log:
            s = app.get("status", "unknown")
            by_status[s] = by_status.get(s, 0) + 1
        return [TextContent(type="text", text=json.dumps({
            "total": total,
            "by_status": by_status,
        }, indent=2))]

    return [TextContent(type="text", text="Unknown action")]

async def _generate_outreach_message(args: Dict) -> List[TextContent]:
    company = args["company_name"]
    role = args["role_title"]
    manager_name = args.get("hiring_manager_name", "there")
    manager_role = args.get("hiring_manager_role", "Hiring Manager")
    background = args["your_background"]
    why_interested = args.get("why_interested", f"I've been following {company}'s work and am impressed by your mission.")
    tone = args.get("tone", "professional")

    tone_styles = {
        "professional": "I would welcome the opportunity to discuss how my background aligns with your team's needs.",
        "casual": "I'd love to chat about how I might be able to contribute to the team.",
        "enthusiastic": f"I'm genuinely excited about the possibility of joining your team and contributing to {company}'s mission!",
    }

    templates = {
        "connection_note": f"Hi {manager_name}, I recently applied for the {role} position at {company}. {why_interested} Would appreciate connecting to stay on your radar. Thanks!",
        "message": f"Hi {manager_name},\n\nI recently applied for the {role} role at {company}. {why_interested}\n\nA bit about me: {background}\n\n{tone_styles.get(tone, tone_styles['professional'])}\n\nWould welcome a brief conversation if you think I might be a fit.\n\nBest regards,\n[Your Name]",
    }

    # Truncate connection note to 300 chars
    conn_note = templates["connection_note"]
    if len(conn_note) > 300:
        conn_note = conn_note[:297] + "..."

    return [TextContent(type="text", text=json.dumps({
        "connection_note": conn_note,
        "message": templates["message"],
        "tips": [
            "Customize the connection note to reference something specific about their work",
            "Keep messages concise - hiring managers are busy",
            "Follow up once after 1 week if no response",
            "Reference a specific project or value of the company"
        ]
    }, indent=2))]

async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())

if __name__ == "__main__":
    asyncio.run(main())