/**
 * Tool Action Configuration
 * Maps each tool button to 2 actions with associated skills and prompts
 * Action 1: Primary (send prompt to chat)
 * Action 2: Secondary (review chatlog + execute with skills)
 */

export const TOOL_ACTIONS = {
  'tool-c-suite': {
    label: 'C-Suite',
    skills: ['agent', 'communication', 'research', 'code-management', 'finance', 'leadership', 'media'],
    actions: {
      primary: {
        label: 'Analyze',
        icon: '📊',
        prompt: (chatlog) => `C-Suite analyze the conversation and provide a consolidated multi-agent report. Review the full chatlog and synthesize perspectives from all relevant sub-agents.`,
        useChatlog: true
      },
      secondary: {
        label: 'Strategic Plan',
        icon: '🎯',
        prompt: (chatlog) => `C-Suite create a strategic action plan based on the conversation. Use leadership + finance skills to produce: 1) Executive summary, 2) Key decisions needed, 3) Resource allocation, 4) Risk assessment, 5) Timeline with milestones. Output as a structured document.`,
        useChatlog: true,
        createArtifact: true
      }
    }
  },

  'tool-hedge-fund-btn': {
    label: 'Hedge-Fund',
    skills: ['finance', 'research', 'agent'],
    actions: {
      primary: {
        label: 'Analyze',
        icon: '📈',
        prompt: (chatlog, input) => {
          const target = input || 'the discussed asset';
          return `Hedge-Fund analyze ${target} - provide Bloomberg Terminal style financial analysis using standard financial models: WACC, FCF, DCF valuation, comparable company analysis, precedent transactions. Include: company/fund overview, financial health metrics (P/E, debt/equity, ROE, profit margins, cash flow, EV/EBITDA), WACC calculation, FCF projection, DCF intrinsic value estimate, peer comparison, investment thesis, risk factors, stock price trend prediction with confidence. Analyze latest 10-K SEC filing (risk factors, MD&A, segment reporting, contingent liabilities, auditor comments). Build predictive model combining fundamental DCF with technical signals to forecast 3-12 months with confidence intervals.`;
        },
        useChatlog: false,
        needsInput: true
      },
      secondary: {
        label: 'Model Review',
        icon: '🔍',
        prompt: (chatlog) => `Hedge-Fund review the chatlog for any discussed assets/tickers. For each mentioned asset, run a quick model health check: 1) Data freshness, 2) Model assumptions validity, 3) Prediction vs actual tracking, 4) Risk factor updates. Output as a model audit report.`,
        useChatlog: true,
        skills: ['finance']
      }
    }
  },

  'tool-daily-report-btn': {
    label: 'Daily Report',
    skills: ['hedge-fund-daily', 'finance', 'research', 'task-management', 'web'],
    actions: {
      primary: {
        label: 'Generate',
        icon: '📋',
        prompt: (chatlog) => `Run hedge-fund-daily skill now: fetch top 10 index funds (SPY, QQQ, IWM, DIA, VTI, VOO, IVV, SCHB, ITOT, BKLC) data from Alpha Vantage/Polygon/Yahoo, analyze current events/breaking news/trending news from Bloomberg/Reuters/CNBC, analyze historical patterns (seasonal, Fed cycles, options expiry), analyze current trading patterns (put/call, VIX term structure, gamma exposure, dark pool flows, ETF flows), run multivariate regression for 24hr prediction (dependent=next_day_return, independent=VIX_change, SPY_momentum, sector_rotation, news_sentiment, flow_data, RSI, MACD, BB_position, put_call_ratio, gamma_exposure), generate prediction for each fund with direction/confidence/key_drivers/risk_factors, push predictions to Markets tile via localStorage with timestamp, save predictions JSON to /home/opc/odysseus-workspace/hedge-fund-reports/, generate markdown report with executive summary/prediction table/error analysis/null hypothesis/regression coefficients/model adjustments/risk factors.`,
        useChatlog: false,
        createArtifact: true
      },
      secondary: {
        label: 'Schedule',
        icon: '⏰',
        prompt: (chatlog) => `Create scheduled task for daily hedge-fund reports at 8PM ET Mon-Fri. Use manage_tasks action=create with: prompt="Run hedge-fund-daily skill: fetch top 10 index funds data, run 8PM prediction with news/historical/flow analysis, push to Markets tile, generate .md report with regression and error tracking.", schedule="0 20 * * 1-5", task_type="llm", timezone="America/New_York". Include skills: hedge-fund-daily, finance, research, web, task-management.`,
        useChatlog: false,
        createTask: true
      }
    }
  },

  'tool-markets-btn': {
    label: 'Markets',
    skills: ['hedge-fund-daily', 'finance', 'research'],
    actions: {
      primary: {
        label: 'Open Panel',
        icon: '📊',
        prompt: (chatlog) => null, // Opens markets panel directly
        useChatlog: false,
        customAction: 'openMarketsPanel'
      },
      secondary: {
        label: 'Market Scan',
        icon: '🔍',
        prompt: (chatlog) => `Run hedge-fund-daily market scan: fetch top 10 index funds data, analyze current events/breaking news/trending news, historical patterns (seasonal, Fed cycles, options expiry), current trading patterns (put/call ratios, VIX term structure, gamma exposure, dark pool flows, ETF flows), run regression for 24hr predictions. Output as market briefing document with: 1) Index levels (SPY, QQQ, IWM, DIA), 2) Sector rotation signals, 3) VIX/fear gauge, 4) Volume/anomaly detection, 5) Earnings calendar, 6) Fed/economic events, 7) Top 10 fund predictions with confidence, 8) Model weights and recent accuracy.`,
        useChatlog: false,
        createArtifact: true
      }
    }
  },

  'tool-palpatine-btn': {
    label: 'Palpatine',
    skills: ['research', 'security', 'agent'],
    actions: {
      primary: {
        label: 'OSINT Scan',
        icon: '🕵️',
        prompt: (chatlog, input) => {
          const target = input || 'the discussed target';
          return `Palpatine OSINT deep scan on ${target}. Use all available OSINT tools: domain intelligence, email breaches, social media footprint, infrastructure mapping, threat actor attribution, dark web mentions, certificate transparency, DNS enumeration, subdomain takeover checks, technology fingerprinting. Output as structured intelligence report with confidence scores.`;
        },
        useChatlog: true,
        needsInput: true
      },
      secondary: {
        label: 'Threat Report',
        icon: '🛡️',
        prompt: (chatlog) => `Palpatine review chatlog for any mentioned targets (domains, IPs, emails, orgs). For each, generate a threat assessment: 1) Current threat level, 2) Attack surface, 3) Known vulnerabilities, 4) Attribution confidence, 5) Recommended mitigations. Output as threat intelligence report.`,
        useChatlog: true,
        skills: ['security', 'research']
      }
    }
  },

  'tool-librarian-btn': {
    label: 'Librarian',
    skills: ['research', 'communication', 'code-management'],
    actions: {
      primary: {
        label: 'Research',
        icon: '📚',
        prompt: (chatlog, input) => {
          const topic = input || 'the discussed topic';
          return `Librarian deep research on ${topic}. Use only credible public-database sources: PubMed, arXiv, SEC EDGAR, WHO, OECD, UNdata, World Bank, government .gov sites, peer-reviewed journals. Exclude: blogs, forums, news aggregators, commercial sites. Provide: 1) Source-verified facts with citations, 2) Consensus vs dissenting views, 3) Data gaps/uncertainties, 4) Primary source links. Output as annotated bibliography + synthesis.`;
        },
        useChatlog: true,
        needsInput: true
      },
      secondary: {
        label: 'Cite Check',
        icon: '🔗',
        prompt: (chatlog) => `Librarian audit the chatlog for claims needing verification. For each factual claim: 1) Identify claim, 2) Search authoritative sources, 3) Verify/contradict with citation, 4) Confidence score. Output as fact-check report with corrected claims and source links.`,
        useChatlog: true,
        skills: ['research', 'communication']
      }
    }
  },

  'tool-marketing-btn': {
    label: 'Marketing',
    skills: ['communication', 'media', 'research'],
    actions: {
      primary: {
        label: 'Create Content',
        icon: '✍️',
        prompt: (chatlog, input) => {
          const topic = input || 'the discussed topic';
          return `Marketing Hub create content for ${topic}. Use communication + media skills. Produce: 1) Blog post (SEO-optimized, 1500+ words), 2) LinkedIn post (professional, 300 words), 3) Twitter/X thread (10 tweets), 4) Substack newsletter (800 words), 5) Email sequence (3 emails). Include hooks, CTAs, hashtags, posting schedule. Output all 5 pieces as separate documents.`;
        },
        useChatlog: true,
        needsInput: true,
        createArtifact: true
      },
      secondary: {
        label: 'Strategy',
        icon: '📈',
        prompt: (chatlog) => `Marketing Hub create a content strategy from the conversation. Analyze: 1) Target audience from context, 2) Key messages/themes, 3) Channel recommendations, 4) Content calendar (30 days), 5) KPIs to track, 6) Distribution plan. Output as marketing strategy document.`,
        useChatlog: true,
        skills: ['communication', 'research'],
        createArtifact: true
      }
    }
  },

  'tool-cybersecurity-btn': {
    label: 'Cyber Security',
    skills: ['security', 'research', 'code-management'],
    actions: {
      primary: {
        label: 'Audit',
        icon: '🔒',
        prompt: (chatlog, input) => {
          const target = input || 'the discussed system';
          return `Cyber Security audit ${target}. Use security + code-management skills. Check: 1) Dependency vulnerabilities (npm, pip, cargo, go mod), 2) Secret exposure (git history, env files, configs), 3) Auth/authorization flaws, 4) Input validation gaps, 5) Encryption at rest/transit, 6) Logging/monitoring coverage, 7) Incident response readiness. Output as security audit report with CVSS scores and remediation priority.`;
        },
        useChatlog: true,
        needsInput: true
      },
      secondary: {
        label: 'Harden',
        icon: '🛠️',
        prompt: (chatlog) => `Cyber Security generate hardening checklist from chatlog context. For any mentioned tech stack: 1) Language/framework specific hardening, 2) Container/security config, 3) CI/CD pipeline security, 4) Infrastructure as Code checks, 5) Runtime protection. Output as executable hardening checklist with commands.`,
        useChatlog: true,
        skills: ['security', 'code-management'],
        createArtifact: true
      }
    }
  },

  'tool-security-audit-btn': {
    label: 'Security Audit',
    skills: ['security', 'research', 'leadership'],
    actions: {
      primary: {
        label: 'Full Audit',
        icon: '📋',
        prompt: (chatlog, input) => {
          const target = input || 'the discussed prototype';
          return `Security Audit comprehensive review of ${target}. Use security + leadership skills. Audit: 1) Threat model completeness, 2) Attack surface mapping, 3) Control effectiveness, 4) Compliance gaps (SOC2, ISO27001, GDPR), 5) Supply chain risk, 6) Incident response plan, 7) Security culture/training. Output as board-ready audit report with risk register.`;
        },
        useChatlog: true,
        needsInput: true
      },
      secondary: {
        label: 'Moat Analysis',
        icon: '🏰',
        prompt: (chatlog) => `Security Audit moat analysis from conversation. Identify: 1) Technical moats (patents, proprietary algorithms, data advantages), 2) Operational moats (network effects, switching costs), 3) Security as competitive advantage, 4) Containerization/isolation maturity, 5) Ecosystem lock-in factors. Output as moat assessment with scoring.`,
        useChatlog: true,
        skills: ['security', 'leadership'],
        createArtifact: true
      }
    }
  },

  'tool-optimize-btn': {
    label: 'Optimize',
    skills: ['agent', 'code-management', 'task-management'],
    actions: {
      primary: {
        label: 'Sweep',
        icon: '🧹',
        prompt: (chatlog) => `Optimize nightly SkyNet sweep. Use agent + code-management + task-management skills. Run: 1) Dead code detection, 2) Dependency pruning, 3) Cache cleanup, 4) Log rotation, 5) Temp file purge, 6) Database vacuum, 7) Skill registry audit (0-use skills), 8) MCP server health, 9) Model endpoint probe, 10) Folder organization (MCPFS). Output as optimization report with before/after metrics.`,
        useChatlog: false
      },
      secondary: {
        label: 'Auto-Fix',
        icon: '🔧',
        prompt: (chatlog) => `Optimize create auto-fix tasks from chatlog issues. For any mentioned: failing tests, slow queries, memory leaks, build errors, deprecated APIs, config drift - create manage_tasks jobs that auto-remediate. Each task: self-contained prompt, verification step, rollback plan. Output as task registry.`,
        useChatlog: true,
        skills: ['agent', 'task-management'],
        createTask: true
      }
    }
  },

  'tool-archivist-btn': {
    label: 'Archivist',
    skills: ['agent', 'communication', 'research'],
    actions: {
      primary: {
        label: 'Document',
        icon: '📖',
        prompt: (chatlog, input) => {
          const target = input || 'the discussed system';
          return `Archivist document ${target}. Use agent + communication skills. Produce: 1) System overview + architecture diagram, 2) Connected systems + data flows, 3) Known errors + workarounds, 4) Pending upgrades + timeline, 5) Behavioral patterns (this file), 6) FAQ + troubleshooting, 7) Quick-start guide, 8) API reference. Chaptered for AI filtering. Separate file per prototype. No secrets.`;
        },
        useChatlog: true,
        needsInput: true,
        createArtifact: true
      },
      secondary: {
        label: 'Index',
        icon: '🗂️',
        prompt: (chatlog) => `Archivist index all systems mentioned in chatlog. For each: create/update Archivist file with current state. Cross-reference connections. Flag: missing docs, stale info, undocumented dependencies, secret leaks. Output as master index + individual Archivist files.`,
        useChatlog: true,
        skills: ['agent', 'communication'],
        createArtifact: true
      }
    }
  },

  'tool-workspace-btn': {
    label: 'Workspace',
    skills: ['agent', 'code-management'],
    actions: {
      primary: {
        label: 'Switch',
        icon: '🔄',
        prompt: (chatlog) => null, // Handled by dropdown
        useChatlog: false,
        customAction: 'workspaceDropdown'
      },
      secondary: {
        label: 'Sync',
        icon: '🔗',
        prompt: (chatlog) => `Workspace sync - synchronize internal and external workspaces. Use agent + code-management. 1) Git status both, 2) Push/pull changes, 3) Sync configs (.env, settings.json), 4) Sync skills registry, 5) Verify MCP servers, 6) Report divergences. Output as sync report.`,
        useChatlog: false,
        createArtifact: true
      }
    }
  },

  'tool-crypto-btn': {
    label: 'Crypto',
    skills: ['crypto-top10', 'finance', 'web'],
    actions: {
      primary: {
        label: 'Update Prices',
        icon: '₿',
        prompt: (chatlog) => `Run crypto-top10 skill: fetch top 10 cryptocurrencies by market cap from CoinGecko API (vs_currency=usd, order=market_cap_desc, per_page=10, price_change_percentage=24h). Save JSON to /home/opc/odysseus-workspace/crypto-reports/latest.json with timestamp. Push to localStorage key "crypto_top10" with {timestamp, coins} for Jarvis HUD Crypto tile real-time update. Return display data with rank, symbol, name, price_usd, change_24h, volume_24h, market_cap for all 10 coins.`,
        useChatlog: false,
        createArtifact: true
      },
      secondary: {
        label: 'Schedule Hourly',
        icon: '⏰',
        prompt: (chatlog) => `Create scheduled task for hourly crypto updates. Use manage_tasks action=create with: prompt="Run crypto-top10 skill: fetch top 10 coins from CoinGecko, save to /home/opc/odysseus-workspace/crypto-reports/, push to localStorage crypto_top10 for Jarvis HUD Crypto tile.", schedule="0 * * * *", task_type="llm", timezone="UTC". Include skills: crypto-top10, finance, web.`,
        useChatlog: false,
        createTask: true
      }
    }
  },

  "tool-job-apps-btn": {
  "label": "Job Apps",
  "skills": [
    "agent",
    "task-management",
    "web",
    "communication"
  ],
  "actions": {
    "primary": {
      "label": "Apply",
      "icon": "\ud83d\udcbc",
      "needsInput": true,
      "inputPrompt": "Paste the job posting URL (a LinkedIn alert link or the company career site):",
      "prompt": (chatlog, input) => `I want to apply to this job: ${input}

Before you start, check what you need and ask me for each missing item in one short checklist:
- the job posting URL (I gave it above)
- company name and job title, if the page needs a login to read
- login credentials, only if the site requires an account (I will paste them in chat)
- whether to stop at the review screen or submit

Then do this:
1. Open the link and read the posting.
2. Find the same role on the company career site.
3. Prepare the tailored resume and cover letter by running this on the machine:
   cd /home/opc/skynet/agents/browser-agent && npm start -- prepare --url "<career-site-url>"
   If you cannot run commands, tell me the exact command to run.
4. Show me the match score, the gaps, and the document paths.
5. Fill the application form and stop before the final submit.
6. Do not submit anything until I approve.`,
      "useChatlog": false
    },
    "secondary": {
      "label": "Run Now",
      "icon": "\u25b6\ufe0f",
      "prompt": "Run the Job Applications agent now using the existing scheduled task.",
      "useChatlog": false,
      "customAction": "runJobAppsAgent"
    }
  }
},

  "tool-deleteme-btn": {
  "label": "DeleteME",
  "skills": [
    "agent",
    "web",
    "security",
    "task-management"
  ],
  "actions": {
    "primary": {
      "label": "Run Now",
      "icon": "\ud83d\uddd1\ufe0f",
      "prompt": "Run the Data Broker Opt-Out agent now: automate CCPA/GDPR opt-out requests to 10 major data brokers (Whitepages, Spokeo, BeenVerified, PeopleFinders, Intelius, MyLife, Radaris, TruePeopleSearch, FastPeopleSearch, FamilyTreeNow). The agent reads my details from its own private config on this host. Do not open, print or repeat that file.",
      "useChatlog": false,
      "customAction": "runDataBrokerOptoutAgent"
    },
    "secondary": {
      "label": "Schedule",
      "icon": "\u23f0",
      "prompt": "Create scheduled task for weekly data broker opt-outs at 2AM UTC Sunday. Use manage_tasks action=create with: prompt=\"Run the Data Broker Opt-Out agent: automate CCPA/GDPR opt-out requests to 10 major data brokers.\", schedule=\"0 2 * * 0\", task_type=\"action\", action=\"run_local\", prompt=\"cd /home/opc/skynet/agents/browser-agent && npm start -- optout\". Include skills: agent, web, security, task-management.",
      "useChatlog": false,
      "createTask": true
    }
  }
},
};

/**
 * Get chatlog as formatted string
 */
export async function getChatlog() {
  try {
    // Try multiple selectors for chat messages
    const selectors = [
      '#chat-history .message',
      '.chat-message',
      '.msg-user, .msg-assistant',
      '[data-message-id]'
    ];

    let messages = [];
    for (const sel of selectors) {
      const els = document.querySelectorAll(sel);
      if (els.length > 0) {
        messages = Array.from(els).map(el => {
          const role = el.classList.contains('msg-user') || el.classList.contains('user') ? 'user' : 'assistant';
          const contentEl = el.querySelector('.content, .message-content, .body, [data-raw]');
          const content = contentEl ? (contentEl.dataset.raw || contentEl.textContent || '') : '';
          return content.trim() ? `${role}: ${content.trim()}` : null;
        }).filter(Boolean);
        if (messages.length > 0) break;
      }
    }

    // Limit to last 50 messages to avoid token overflow
    return messages.slice(-50).join('\n\n');
  } catch (e) {
    console.error('Failed to get chatlog:', e);
    return '';
  }
}

/**
 * Get last user message from chatlog
 */
export function getLastUserMessage(chatlog) {
  const lines = chatlog.split('\n');
  for (let i = lines.length - 1; i >= 0; i--) {
    if (lines[i].startsWith('user:')) {
      return lines[i].substring(5).trim();
    }
  }
  return '';
}

/**
 * Inject skills into the prompt for the model
 */
export function buildSkillPrompt(skills, chatlog, basePrompt) {
  const skillList = skills.join(', ');
  const chatlogSection = chatlog ? `\n\n--- CHATLOG (last 50 messages) ---\n${chatlog}\n--- END CHATLOG ---` : '';
  return `${basePrompt}${chatlogSection}\n\n[SKILLS TO USE: ${skillList}]`;
}

/**
 * Execute tool action with proper skill injection
 */
export async function executeToolAction(toolId, actionType, customInput = null) {
  const config = TOOL_ACTIONS[toolId];
  if (!config) {
    console.error('Unknown tool:', toolId);
    return;
  }

  const action = config.actions[actionType];
  if (!action) {
    console.error('Unknown action:', actionType, 'for tool:', toolId);
    return;
  }

  // Handle custom actions (panel opening, dropdowns)
  if (action.customAction) {
    if (action.customAction === 'openMarketsPanel') {
      const mod = await import('./markets.js?v=65581cda17');
      if (mod.openMarkets) mod.openMarkets();
    } else if (action.customAction === 'workspaceDropdown') {
      // Workspace dropdown is handled by CSS/HTML
      const dropdown = document.getElementById('workspace-dropdown-menu');
      if (dropdown) dropdown.style.display = dropdown.style.display === 'block' ? 'none' : 'block';
    } else if (action.customAction === 'runJobAppsAgent') {
      const JOB_TASK_ID = '7582025b-dd00-4877-91bd-a8fc76c5b766';
      const jobResp = await fetch('/api/tasks/' + encodeURIComponent(JOB_TASK_ID) + '/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' }
      });
      const jobData = await jobResp.json().catch(() => ({}));
      if (jobResp.ok) {
        alert('Job Applications agent started');
      } else if (jobResp.status === 404) {
        alert('Job Applications task not found. Open the Tasks panel once, then retry.');
      } else if (jobResp.status === 409) {
        alert('Job Applications agent is already running');
      } else {
        alert('Failed to start: ' + (jobData.detail || jobData.message || jobData.error || ('HTTP ' + jobResp.status)));
      }
    } else if (action.customAction === 'runDataBrokerOptoutAgent') {
      const OPTOUT_TASK_ID = '9f6015b9-9215-483b-8dcb-8d59e6f4592e';
      const optResp = await fetch('/api/tasks/' + encodeURIComponent(OPTOUT_TASK_ID) + '/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' }
      });
      const optData = await optResp.json().catch(() => ({}));
      if (optResp.ok) {
        alert('Data Broker Opt-Out agent started');
      } else if (optResp.status === 404) {
        alert('Data Broker Opt-Out task not found. Open the Tasks panel once, then retry.');
      } else if (optResp.status === 409) {
        alert('Data Broker Opt-Out agent is already running');
      } else {
        alert('Failed to start: ' + (optData.detail || optData.message || optData.error || ('HTTP ' + optResp.status)));
      }
    }
    // Clear the "Processing…" badge; these custom actions do not stream to chat.
    const itemEl = document.getElementById(toolId);
    if (itemEl) {
      itemEl.dataset.processing = '0';
      itemEl.classList.remove('processing');
    }
    const badgeEl = document.getElementById(toolId + '-status');
    if (badgeEl) { badgeEl.style.display = 'none'; badgeEl.textContent = 'Processing…'; }
    return;
  }


  // Get chatlog if needed
  let chatlog = '';
  if (action.useChatlog) {
    chatlog = await getChatlog();
  }

  // Build prompt
  let prompt;
  if (action.needsInput && customInput) {
    prompt = action.prompt(chatlog, customInput);
  } else if (action.needsInput && !customInput) {
    // Prompt user for input
    const question = action.inputPrompt || 'Enter target (ticker, domain, topic, system, etc.):';
    const input = prompt(`${config.label} - ${action.label}\n\n${question}`);
    if (!input || input.trim() === '') return;
    prompt = action.prompt(chatlog, input.trim());
  } else {
    prompt = action.prompt(chatlog);
  }

  if (!prompt) return;

  // Inject skills
  const skillsToUse = action.skills || config.skills;
  const finalPrompt = buildSkillPrompt(skillsToUse, chatlog, prompt);

  // Add artifact/task directives
  if (action.createArtifact) {
    finalPrompt += '\n\n[CREATE ARTIFACT: Output as structured document using create_document]';
  }
  if (action.createTask) {
    finalPrompt += '\n\n[CREATE TASK: Use manage_tasks action=create with recurring schedule]';
  }

  // Send to chat
  const msgInput = document.getElementById('message');
  if (msgInput) {
    msgInput.value = finalPrompt;
    msgInput.focus();
    msgInput.dispatchEvent(new Event('input', { bubbles: true }));
    const sendBtn = document.querySelector('.send-btn') || document.getElementById('send-btn');
    if (sendBtn && !sendBtn.disabled) {
      setTimeout(() => sendBtn.click(), 100);
    } else {
      setTimeout(() => {
        const enterEvent = new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true });
        msgInput.dispatchEvent(enterEvent);
      }, 100);
    }
  }

  // Show processing state
  const btn = document.getElementById(toolId);
  if (btn) {
    btn.dataset.processing = '1';
    btn.classList.add('processing');
    const statusEl = document.getElementById(toolId + '-status');
    if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }

    // Reset after streaming completes
    const resetTool = () => {
      btn.dataset.processing = '0';
      btn.classList.remove('processing');
      if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; }
    };
    let checks = 0;
    const maxChecks = 120;
    const poll = setInterval(() => {
      checks++;
      const sendBtn = document.querySelector('.send-btn');
      const mode = sendBtn ? (sendBtn.dataset.mode || '') : '';
      const isStreaming = mode === 'streaming' || mode === 'stop';
      if (checks > 10 && !isStreaming) { clearInterval(poll); resetTool(); return; }
      if (checks >= maxChecks) { clearInterval(poll); resetTool(); }
    }, 500);
  }
}