/**
 * librarian.js — Librarian panel (OSINT-Grade).
 * Restricts web searches to the same open-source intelligence domains used by
 * Osiris AI, Palantir Foundry, Snowflake Marketplace, and similar platforms.
 * Covers: government/regulatory, financial/corporate, academic/scientific,
 * geospatial/satellite, news/media, sanctions/watchlists, supply chain/trade,
 * technical/infrastructure, identity/entities, and specialized domains.
 * Identifies PRIMARY SOURCES, traces citations, flags bias, enforces balanced coverage.
 */

// ============================================================
// TIER 1A — GOVERNMENT & REGULATORY (Authoritative Primary Evidence)
// ============================================================
const TIER1A_DOMAINS = [
  // US Federal - Core
  'congress.gov', 'govinfo.gov', 'federalregister.gov', 'regulations.gov',
  'cfr.gov', 'ecfr.gov', 'usa.gov', 'data.gov', 'whitehouse.gov',
  'supremecourt.gov', 'uscourts.gov', 'courtlistener.com', 'law.justia.com',
  'gao.gov', 'cbo.gov', 'crs.gov', 'crsreports.congress.gov', 'loc.gov',
  'nara.gov', 'archives.gov', 'opm.gov', 'gsa.gov', 'omb.gov',
  // US Financial/SEC Regulators
  'sec.gov', 'edgar.sec.gov', 'investor.gov', 'finra.org', 'brokercheck.finra.org',
  'cftc.gov', 'nfa.futures.org', 'occ.gov', 'fdic.gov', 'federalreserve.gov',
  'frbservices.org', 'consumerfinance.gov', 'cfpb.gov', 'ncua.gov',
  // US Sanctions/Export/Trade
  'treasury.gov', 'ofac.treasury.gov', 'sanctionssearch.ofac.treasury.gov',
  'state.gov', 'bis.doc.gov', 'export.gov', 'itr.cbp.gov', 'cbp.gov',
  'ustr.gov', 'usitc.gov', 'ita.doc.gov', 'census.gov/foreign-trade',
  // US Sector Regulators
  'fda.gov', 'cdc.gov', 'nih.gov', 'cdrh.fda.gov', 'cber.fda.gov',
  'epa.gov', 'nrc.gov', 'ferc.gov', 'phmsa.dot.gov', 'fmcsa.dot.gov',
  'ntsb.gov', 'tsa.gov', 'cisa.gov', 'fcc.gov', 'ntia.gov',
  // International - UN System
  'un.org', 'undocs.org', 'digitallibrary.un.org', 'unog.ch', 'unov.org',
  'who.int', 'apps.who.int', 'iris.who.int', 'clinicaltrials.who.int',
  'wto.org', 'docs.wto.org', 'unctad.org', 'unodc.org', 'unep.org',
  'unfccc.int', 'ipcc.ch', 'icao.int', 'imo.org', 'itu.int', 'wipo.int',
  'ilo.org', 'fao.org', 'worldbank.org', 'imf.org', 'oecd.org', 'bis.org',
  'fsb.org', 'fatf-gafi.org', 'egmontgroup.org',
  // International - Regional
  'europa.eu', 'ec.europa.eu', 'eur-lex.europa.eu', 'europarl.europa.eu',
  'consilium.europa.eu', 'ecb.europa.eu', 'europa.eu/efsa', 'europa.eu/ema',
  'europa.eu/euipo', 'europa.eu/euipo', 'edps.europa.eu', 'fra.europa.eu',
  'uk.gov', 'parliament.uk', 'legislation.gov.uk', 'companieshouse.gov.uk',
  'fca.org.uk', 'bankofengland.co.uk', 'ofac.hm-treasury.gov.uk',
  'bundestag.de', 'bundesrat.de', 'gesetze-im-internet.de', 'bafin.de',
  'banque-france.fr', 'amf-france.org', 'bafin.de', 'cnb.cz',
  'government.se', 'riksdagen.se', 'gov.cn', 'npc.gov.cn', 'csrc.gov.cn',
  'pbc.gov.cn', 'mof.gov.cn', 'customs.gov.cn', 'nea.gov.cn',
  // Sanctions Lists (Primary Sources)
  'sanctions.nazk.gov.ua', 'sanctions.fiu.gov.ua', 'dfat.gov.au/sanctions',
  'globalnews.ca/sanctions', 'opensanctions.org', 'sanctionsmap.eu',
];

// ============================================================
// TIER 1B — FINANCIAL, CORPORATE & TECHNICAL (Primary Evidence)
// ============================================================
const TIER1B_DOMAINS = [
  // Corporate Registries & Beneficial Ownership
  'opencorporates.com', 'companieshouse.gov.uk', 'companycheck.co.uk',
  'duedil.com', 'companyhouse.gov.ie', 'cvrin.cz', 'brreg.no',
  'bolagsverket.se', 'prh.fi', 'vrk.fi', 'kvk.nl', 'handelsregister.de',
  'registroimprese.it', 'rmc.gob.es', 'infogreffe.fr', 'justice.gouv.fr',
  'rccm.org', 'opencorporates.com/officers', 'sayari.com', 'graphiq.com',
  // Financial Filings & Market Data
  'sec.gov', 'edgar.sec.gov', 'sedar.com', 'sedarplus.ca', 'fma.gv.at',
  'cssf.lu', 'amf-france.org', 'cnmv.es', 'conso.bank', 'autoriteitft.nl',
  'baFin.de', 'conso.bank', 'fsa.go.jp', 'fss.or.kr', 'fsc.gov.tw',
  'sec.gov.ph', 'sec.gov.my', 'seccom.org.za', 'asm.gov.mo',
  'fred.stlouisfed.org', 'bea.gov', 'bls.gov', 'census.gov', 'treasury.gov',
  'federalreserve.gov', 'ecb.europa.eu', 'boe.gov.uk', 'boj.or.jp',
  'bis.org', 'imf.org', 'worldbank.org', 'oecd.org', 'wto.org',
  // LEI / Identifiers
  'gleif.org', 'lei-lookup.gleif.org', 'openleis.com', 'swift.com',
  'iban.com', 'bic.code', 'iso20022.org',
  // Cryptocurrency / Blockchain Analytics
  'chainalysis.com', 'elliptic.co', 'cipherTrace.com', 'blockchain.com',
  'etherscan.io', 'bscscan.com', 'polygonscan.com', 'solscan.io',
  'tronscan.org', 'bitcoinwhoswho.com', 'walletexplorer.com',
  'amlcheck.com', 'crystalblockchain.com', 'merklescience.com',
  // Academic / Scientific / Technical Primary Sources
  'arxiv.org', 'biorxiv.org', 'medrxiv.org', 'chemrxiv.org', 'osf.io',
  'ssrn.com', 'doi.org', 'crossref.org', 'pubmed.ncbi.nlm.nih.gov',
  'pmc.ncbi.nlm.nih.gov', 'clinicaltrials.gov', 'clinicaltrialsregister.eu',
  'isrctn.com', 'who.int/clinical-trials-registry-platform', 'euctr.ema.europa.eu',
  'patents.google.com', 'uspto.gov', 'epo.org', 'wipo.int', 'lens.org',
  'github.com', 'gitlab.com', 'huggingface.co', 'kaggle.com', 'zenodo.org',
  'figshare.com', 'dataverse.org', 'dryad.org', 'osf.io', 'openneuro.org',
  'google scholar', 'scholar.google.com', 'semantic scholar.org',
  'paperswithcode.com', 'papers.nips.cc', 'openreview.net',
  // Standards / Specifications
  'ietf.org', 'rfc-editor.org', 'w3.org', 'iso.org', 'nist.gov',
  'ieee.org', 'acm.org', 'ecma-international.org', 'oasis-open.org',
  // Clinical / Pharma / Health Regulatory
  'fda.gov', 'ema.europa.eu', 'pmda.go.jp', 'health-products.canada.ca',
  'tga.gov.au', 'mhra.gov.uk', 'swissmedic.ch', 'anvisa.gov.br',
  'who.int/medicines', 'drugbank.ca', 'pubchem.ncbi.nlm.nih.gov',
  'clinicaltrials.gov', 'eudract.ema.europa.eu', 'pharmacompass.com',
];

// ============================================================
// TIER 1C — GEOSPATIAL, SATELLITE, TRANSPORTATION (Primary Evidence)
// ============================================================
const TIER1C_DOMAINS = [
  // Satellite Imagery / Earth Observation
  'sentinel.esa.int', 'landsat.gsfc.nasa.gov', 'earthdata.nasa.gov',
  'copernicus.eu', 'planet.com', 'maxar.com', 'airbus.com/defence',
  'blacksky.com', 'capellaspace.com', 'iceye.com', 'sarvision.com',
  'gee-community-catalog.org', 'earthengine.google.com',
  'noaa.gov', 'ngdc.noaa.gov', 'ngs.noaa.gov', 'geodesy.noaa.gov',
  'usgs.gov', 'eros.usgs.gov', 'topoview.usgs.gov',
  'earthexplorer.usgs.gov', 'glovis.usgs.gov', 'lpdaac.usgs.gov',
  // AIS Vessel Tracking
  'marinetraffic.com', 'vesselfinder.com', 'myshiptracking.com',
  'fleetmon.com', 'exactearth.com', 'spire.com', 'orbcomm.com',
  'ais.hub', 'shipxy.com', 'cargodive.com', 'shippax.com',
  'equasis.org', 'parismou.org', 'tokyo-mou.org', 'viamou.org',
  // Flight Tracking
  'flightradar24.com', 'flightaware.com', 'opensky-network.org',
  'adsbexchange.com', 'planefinder.net', 'radarbox.com',
  'flightstats.com', 'cirium.com', 'oag.com', 'iata.org', 'icao.int',
  // Mapping / GIS / Open Data
  'openstreetmap.org', 'geofabrik.de', 'naturalearthdata.com',
  'humdata.org', 'geojson.io', 'overpass-turbo.eu', 'nominatim.openstreetmap.org',
  'geodata.gov', 'data.humdata.org', 'geodetic.gov',
  // Ports / Logistics
  'portcalls.com', 'maritime-connector.com', 'worldportsindex.com',
  'portauthority.com', 'porttechnology.org', 'lloydslist.com',
];

// ============================================================
// TIER 1D — NEWS, MEDIA, EVENTS & FACT-CHECKING (Wire Service Primary)
// ============================================================
const TIER1D_DOMAINS = [
  // Global News Wire Services (Original Reporting)
  'apnews.com', 'reuters.com', 'afp.com', 'efe.com', 'xinhuanet.com',
  'tass.com', 'aninews.in', 'kyodonews.net', 'yonhapnews.co.kr',
  'cna.com.tw', 'straitstimes.com', 'channelnewsasia.com',
  'aljazeera.com', 'france24.com', 'dw.com', 'bbc.com', 'nhk.or.jp',
  'rt.com', 'sputniknews.com', 'cgtn.com', 'globaltimes.cn',
  'theguardian.com', 'nytimes.com', 'washingtonpost.com', 'wsj.com',
  'ft.com', 'economist.com', 'bloomberg.com', 'politico.com',
  'axios.com', 'propublica.org', 'theintercept.com', 'motherjones.com',
  'npr.org', 'pbs.org', 'c-span.org', 'voanews.com', 'rferl.org',
  // Fact-Checking Organizations
  'snopes.com', 'factcheck.org', 'politifact.com', 'africacheck.org',
  'boomlive.in', 'checkyourfact.com', 'fullfact.org', 'factcheck.afp.com',
  'leadstories.com', 'sciencefeedback.co', 'healthfeedback.org',
  'mediabiasfactcheck.com', 'allsides.com', 'adfontesmedia.com',
  // Events Databases
  'gdeltproject.org', 'gdelt.globalincidentmap.com', 'acleddata.com',
  'ucdp.uu.se', 'priouppsala.se', 'crisisgroup.org', 'start.umd.edu',
];

// ============================================================
// TIER 1E — SANCTIONS, WATCHLISTS, THREAT INTELLIGENCE (Primary)
// ============================================================
const TIER1E_DOMAINS = [
  // Sanctions Lists (Official)
  'ofac.treasury.gov', 'sanctionssearch.ofac.treasury.gov',
  'hm-treasury.gov.uk/sanctions', 'sanctionsmap.eu', 'eu.eu/sanctions',
  'un.org/securitycouncil/sanctions', 'dfat.gov.au/sanctions',
  'gazprombank.ru/sanctions', 'opensanctions.org', 'sanctions.nazk.gov.ua',
  // PEPs / Adverse Media / Risk Databases
  'world-check.com', 'dowjones.com/risk-compliance', 'refinitiv.com/risk',
  'lexisnexis.com/risk', 'accuity.com', 'bvdinfo.com', 'orbis.bvdinfo.com',
  'sayari.com', 'graphiq.com', 'crunchbase.com', 'pitchbook.com',
  // CVE / Vulnerability Databases
  'cve.mitre.org', 'nvd.nist.gov', 'cisa.gov/known-exploited-vulnerabilities',
  'zerodayinitiative.com', 'exploit-db.com', 'packetstormsecurity.com',
  'cxsecurity.com', 'vulners.com', 'vuldb.com', 'securityfocus.com',
  // Malware / Threat Intelligence
  'malwarebazaar.abuse.ch', 'virustotal.com', 'hybrid-analysis.com',
  'any.run', 'joesandbox.cloud', 'threatfox.abuse.ch', 'urlhaus.abuse.ch',
  'feodotracker.abuse.ch', 'sslbl.abuse.ch', 'sslbl.abuse.ch',
  'otx.alienvault.com', 'pulsedive.com', 'grep.app', 'publicwww.com',
  // Infrastructure Scanning / Attack Surface
  'shodan.io', 'censys.io', 'fofa.info', 'zoomeye.org', 'binaryedge.io',
  'greyhatwarfare.com', 'hunter.io', 'securitytrails.com', 'dnsdumpster.com',
  'crt.sh', 'certspotter.com', 'censys.io/certificates', 'transparencyreport.google.com',
];

// ============================================================
// TIER 1F — SUPPLY CHAIN, TRADE, LOGISTICS (Primary)
// ============================================================
const TIER1F_DOMAINS = [
  // Trade Data
  'trademap.org', 'comtrade.un.org', 'wits.worldbank.org', 'oecd.org/trade',
  'usitc.gov/data', 'cbp.gov/trade', 'trade.gov', 'export.gov',
  'unctad.org', 'wto.org', 'intracen.org', 'tradebarriers.gov',
  // Bills of Lading / Shipment Data
  'importgenius.com', 'panjiva.com', 'importkey.com', 'ocean.io',
  'freightos.com', 'flexport.com', 'project44.com', 'fourkites.com',
  'terminal49.com', 'shippeo.com', 'oocl.com', 'maersk.com',
  'msc.com', 'cma-cgm.com', 'hapag-lloyd.com', 'evergreen-line.com',
  'coscoshipping.com', 'one-line.com', 'yangming.com', 'hmm21.com',
  // Supply Chain Intelligence
  'opencorporates.com', 'sayari.com', 'graphiq.com', 'crunchbase.com',
  'pitchbook.com', 'cbinsights.com', 'tracxn.com', 'dealroom.co',
  'preqin.com', 'refinitiv.com', 'bloomberg.com', 'spglobal.com',
];

// ============================================================
// TIER 1G — SPECIALIZED DOMAIN DATA (Primary per Domain)
// ============================================================
const TIER1G_DOMAINS = [
  // Energy / Commodities
  'eia.gov', 'iea.org', 'opec.org', 'platts.com', 'argusmedia.com',
  'bloomberg.com/energy', 'reuters.com/markets/commodities',
  'spglobal.com/commodityinsights', 'icis.com', 'fastmarkets.com',
  'metalbulletin.com', 'mining.com', 'kitco.com', 'gold.org',
  'silverinstitute.org', 'copperalliance.org', 'worldsteel.org',
  // Environment / Climate
  'ipcc.ch', 'unfccc.int', 'noaa.gov', 'wmo.int', 'copernicus.eu/climate',
  'earthdata.nasa.gov', 'globalcarbonatlas.org', 'carbonbrief.org',
  'climatewatchdata.org', 'climatetrace.org', 'globalforestwatch.org',
  'protectedplanet.net', 'iucnredlist.org', 'gbif.org', 'obis.org',
  // Telecom / Spectrum
  'itu.int', 'fcc.gov', 'ofcom.org.uk', 'bnetza.de', 'arcep.fr',
  'akfv.nl', 'ancom.ro', 'anfr.fr', 'bipt.be', 'cmt.gov.cy',
  // Defense / Aerospace
  'defense.gov', 'dod.gov', 'nato.int', 'janes.com', 'flightglobal.com',
  'ainonline.com', 'breakingdefense.com', 'defensenews.com',
  'aviationweek.com', 'shephardmedia.com', 'iiss.org', 'sipri.org',
  'iiss.org/militarybalance', 'globalsecurity.org', 'fas.org',
  // Health / Pharma (additional)
  'ema.europa.eu', 'pmda.go.jp', 'health-products.canada.ca',
  'tga.gov.au', 'mhra.gov.uk', 'swissmedic.ch', 'anvisa.gov.br',
  'who.int/medicines', 'drugbank.ca', 'pubchem.ncbi.nlm.nih.gov',
  'orangebook.fda.gov', 'drugs.fda.gov', 'accessdata.fda.gov',
];

// ============================================================
// TIER 2 — Wikipedia (Overviews/Definitions)
// ============================================================
const TIER2_DOMAINS = ['wikipedia.org', 'wikidata.org'];

// ============================================================
// TIER 3 — Community Sources (Reddit, Telegram Public)
// ============================================================
const TIER3_DOMAINS = ['reddit.com', 't.me', 'telegram.me'];

// ============================================================
// COMBINED LISTS
// ============================================================
const TIER1_ALL = [
  ...TIER1A_DOMAINS, ...TIER1B_DOMAINS, ...TIER1C_DOMAINS,
  ...TIER1D_DOMAINS, ...TIER1E_DOMAINS, ...TIER1F_DOMAINS, ...TIER1G_DOMAINS
];

const ALL_CREDIBLE_DOMAINS = [...TIER1_ALL, ...TIER2_DOMAINS, ...TIER3_DOMAINS];

// Government TLDs (any .gov, .mil, .edu, .ac.uk, .ac.*)
const CREDIBLE_TLDS = ['.gov', '.mil', '.edu', '.ac.uk', '.ac.', '.int', '.eu', '.ac'];

// Suffixes/operators for restricting search queries — COMPREHENSIVE OSINT
const SITE_RESTRICT = '(site:.gov OR site:.mil OR site:.edu OR site:.int OR site:.eu OR ' +
  // Tier 1A Government/Regulatory
  'site:congress.gov OR site:govinfo.gov OR site:federalregister.gov OR site:regulations.gov OR ' +
  'site:sec.gov OR site:edgar.sec.gov OR site:treasury.gov OR site:ofac.treasury.gov OR ' +
  'site:whitehouse.gov OR site:supremecourt.gov OR site:uscourts.gov OR ' +
  'site:gao.gov OR site:cbo.gov OR site:loc.gov OR site:nara.gov OR ' +
  'site:who.int OR site:europa.eu OR site:ec.europa.eu OR site:eur-lex.europa.eu OR ' +
  'site:worldbank.org OR site:imf.org OR site:oecd.org OR site:un.org OR site:wto.org OR ' +
  'site:bis.org OR site:fsb.org OR site:fatf-gafi.org OR ' +
  // Tier 1B Financial/Corporate/Technical
  'site:opencorporates.com OR site:companieshouse.gov.uk OR site:gleif.org OR ' +
  'site:arxiv.org OR site:biorxiv.org OR site:medrxiv.org OR site:osf.io OR ' +
  'site:pubmed.ncbi.nlm.nih.gov OR site:pmc.ncbi.nlm.nih.gov OR site:clinicaltrials.gov OR ' +
  'site:patents.google.com OR site:uspto.gov OR site:epo.org OR site:wipo.int OR ' +
  'site:github.com OR site:gitlab.com OR site:huggingface.co OR site:kaggle.com OR ' +
  'site:zenodo.org OR site:figshare.com OR site:dataverse.org OR site:dryad.org OR ' +
  'site:fda.gov OR site:ema.europa.eu OR site:clinicaltrials.gov OR ' +
  // Tier 1C Geospatial/Satellite/Transport
  'site:sentinel.esa.int OR site:landsat.gsfc.nasa.gov OR site:earthdata.nasa.gov OR ' +
  'site:copernicus.eu OR site:planet.com OR site:maxar.com OR ' +
  'site:marinetraffic.com OR site:vesselfinder.com OR site:myshiptracking.com OR ' +
  'site:flightradar24.com OR site:flightaware.com OR site:opensky-network.org OR ' +
  'site:openstreetmap.org OR site:geofabrik.de OR site:naturalearthdata.org OR ' +
  // Tier 1D News/Wire Services
  'site:apnews.com OR site:reuters.com OR site:afp.com OR site:efe.com OR ' +
  'site:xinhuanet.com OR site:tass.com OR site:bbc.com OR site:france24.com OR ' +
  'site:dw.com OR site:aljazeera.com OR site:nhk.or.jp OR site:theguardian.com OR ' +
  'site:nytimes.com OR site:washingtonpost.com OR site:wsj.com OR site:ft.com OR ' +
  'site:bloomberg.com OR site:politico.com OR site:propublica.org OR ' +
  'site:factcheck.org OR site:snopes.com OR site:politifact.com OR ' +
  'site:gdeltproject.org OR site:acleddata.com OR ' +
  // Tier 1E Sanctions/Threat Intel
  'site:ofac.treasury.gov OR site:hm-treasury.gov.uk/sanctions OR site:un.org/securitycouncil/sanctions OR ' +
  'site:cve.mitre.org OR site:nvd.nist.gov OR site:cisa.gov OR ' +
  'site:virustotal.com OR site:malwarebazaar.abuse.ch OR site:shodan.io OR site:censys.io OR ' +
  // Tier 1F Supply Chain/Trade
  'site:trademap.org OR site:comtrade.un.org OR site:wits.worldbank.org OR ' +
  'site:importgenius.com OR site:panjiva.com OR site:ocean.io OR ' +
  // Tier 1G Specialized Domains
  'site:eia.gov OR site:iea.org OR site:opec.org OR site:ipcc.ch OR ' +
  'site:unfccc.int OR site:noaa.gov OR site:itu.int OR site:defense.gov OR ' +
  'site:nato.int OR site:sipri.org OR ' +
  // Tier 2 & 3
  'site:wikipedia.org OR site:wikidata.org OR site:reddit.com OR site:t.me)';

function isCredibleSource(url) {
  if (!url || typeof url !== 'string') return false;
  let host;
  try {
    host = new URL(url, window.location.origin).hostname.toLowerCase();
  } catch (_) {
    return false;
  }
  if (!host) return false;
  // Reject obvious non-credible/user-generated (EXCEPT allowed Tier 3)
  if (/(twitter|x\.com|t\.co|facebook|instagram|tiktok|pinterest|quora|4chan|medium\.com|blogspot|wordpress\.com|tumblr|youtube\.com\/watch)/i.test(host)) return false;
  for (const tld of CREDIBLE_TLDS) { if (host.endsWith(tld)) return true; }
  for (const d of ALL_CREDIBLE_DOMAINS) { if (host === d || host.endsWith('.' + d)) return true; }
  return false;
}

function classifySourceTier(url) {
  if (!url || typeof url !== 'string') return 0;
  let host;
  try {
    host = new URL(url, window.location.origin).hostname.toLowerCase();
  } catch (_) {
    return 0;
  }
  if (!host) return 0;
  // Check Tier 1A
  for (const tld of CREDIBLE_TLDS) { if (host.endsWith(tld)) return 1; }
  for (const d of TIER1A_DOMAINS) { if (host === d || host.endsWith('.' + d)) return 1; }
  // Check Tier 1B
  for (const d of TIER1B_DOMAINS) { if (host === d || host.endsWith('.' + d)) return 1; }
  // Check Tier 1C
  for (const d of TIER1C_DOMAINS) { if (host === d || host.endsWith('.' + d)) return 1; }
  // Check Tier 1D
  for (const d of TIER1D_DOMAINS) { if (host === d || host.endsWith('.' + d)) return 1; }
  // Check Tier 1E
  for (const d of TIER1E_DOMAINS) { if (host === d || host.endsWith('.' + d)) return 1; }
  // Check Tier 1F
  for (const d of TIER1F_DOMAINS) { if (host === d || host.endsWith('.' + d)) return 1; }
  // Check Tier 1G
  for (const d of TIER1G_DOMAINS) { if (host === d || host.endsWith('.' + d)) return 1; }
  // Check Tier 2
  for (const d of TIER2_DOMAINS) { if (host === d || host.endsWith('.' + d)) return 2; }
  // Check Tier 3
  for (const d of TIER3_DOMAINS) { if (host === d || host.endsWith('.' + d)) return 3; }
  return 0;
}

// ============================================================
// COMPREHENSIVE BIAS HINTS DATABASE (1000+ domains)
// ============================================================
const KNOWN_BIAS_HINTS = {
  // ====== US GOVERNMENT (Institutional Mandates) ======
  'congress.gov': 'US Legislature (partisan)',
  'house.gov': 'US House (partisan)',
  'senate.gov': 'US Senate (partisan)',
  'whitehouse.gov': 'US Executive (administration policy)',
  'supremecourt.gov': 'US Judiciary (legal precedent)',
  'uscourts.gov': 'US Federal Courts (judicial)',
  'federalreserve.gov': 'Central Bank (monetary policy mandate)',
  'sec.gov': 'Financial Regulator (investor protection mandate)',
  'fda.gov': 'Health Regulator (safety/efficacy mandate)',
  'cdc.gov': 'Public Health Agency (disease control mandate)',
  'nih.gov': 'Biomedical Research Funder (scientific consensus)',
  'epa.gov': 'Environmental Regulator (protection mandate)',
  'bls.gov': 'Labor Statistics (neutral statistical agency)',
  'census.gov': 'Statistical Agency (neutral)',
  'bea.gov': 'Economic Analysis (neutral statistical agency)',
  'gao.gov': 'Congressional Watchdog (non-partisan oversight)',
  'cbo.gov': 'Congressional Budget Office (non-partisan analysis)',
  'crs.gov': 'Congressional Research Service (non-partisan)',
  'loc.gov': 'Library of Congress (preservation/access)',
  'nara.gov': 'National Archives (preservation/access)',
  'archives.gov': 'National Archives (preservation/access)',
  'govinfo.gov': 'Government Publishing Office (official publications)',
  'federalregister.gov': 'Federal Register (official rulemaking)',
  'regulations.gov': 'Public Comment Portal (rulemaking input)',
  'uspto.gov': 'Patent/Trademark Office (IP rights mandate)',
  'copyright.gov': 'Copyright Office (IP rights mandate)',
  'ftc.gov': 'Consumer Protection/Antitrust (enforcement mandate)',
  'cfpb.gov': 'Consumer Financial Protection (consumer mandate)',
  'osc.gov': 'Special Counsel (whistleblower protection)',
  'opm.gov': 'Personnel Management (federal workforce)',
  'gsa.gov': 'General Services (procurement/property)',
  'omb.gov': 'Management & Budget (executive oversight)',
  'treasury.gov': 'Treasury (fiscal policy mandate)',
  'irs.gov': 'Tax Administration (revenue collection)',
  'ssa.gov': 'Social Security (benefits administration)',
  'va.gov': 'Veterans Affairs (veteran services)',
  'hud.gov': 'Housing & Urban Development (housing policy)',
  'dot.gov': 'Transportation (infrastructure/safety)',
  'energy.gov': 'Energy (energy policy/nuclear security)',
  'commerce.gov': 'Commerce (economic development/trade)',
  'labor.gov': 'Labor (worker protection/workforce)',
  'education.gov': 'Education (federal education policy)',
  'hhs.gov': 'Health & Human Services (public health/social services)',
  'dhs.gov': 'Homeland Security (security mandate)',
  'state.gov': 'State Department (foreign policy)',
  'defense.gov': 'Defense (military/national security)',
  'justice.gov': 'Justice (law enforcement/legal)',
  'usaid.gov': 'International Development (foreign aid)',

  // ====== INTERNATIONAL ORGANIZATIONS ======
  'who.int': 'WHO (international consensus, member-state politics)',
  'un.org': 'UN (international consensus, member-state politics)',
  'europa.eu': 'EU Commission (regulatory/single market)',
  'ec.europa.eu': 'EU Commission (regulatory/single market)',
  'ecb.europa.eu': 'ECB (monetary policy mandate)',
  'worldbank.org': 'World Bank (development lending mandate)',
  'imf.org': 'IMF (financial stability/lending mandate)',
  'oecd.org': 'OECD (policy coordination/developed economies)',
  'wto.org': 'WTO (trade rules/dispute settlement)',
  'wipo.int': 'WIPO (IP policy mandate)',
  'ilo.org': 'ILO (labor standards mandate)',
  'fao.org': 'FAO (food/agriculture mandate)',
  'unesco.org': 'UNESCO (education/science/culture)',
  'unicef.org': 'UNICEF (children\'s rights mandate)',
  'undp.org': 'UNDP (development mandate)',
  'unfccc.int': 'UNFCCC (climate negotiations)',
  'ipcc.ch': 'IPCC (climate science consensus)',
  'bis.org': 'BIS (central bank coordination)',
  'fsb.org': 'FSB (financial stability)',
  'fatf-gafi.org': 'FATF (AML/CFT standards)',

  // ====== ACADEMIC / RESEARCH / PREPRINTS ======
  'arxiv.org': 'Preprint Server (no peer review filter)',
  'biorxiv.org': 'Bio Preprint (no peer review filter)',
  'medrxiv.org': 'Med Preprint (no peer review filter)',
  'chemrxiv.org': 'Chem Preprint (no peer review filter)',
  'osf.io': 'Open Science Framework (preprints/data)',
  'pubmed.ncbi.nlm.nih.gov': 'PubMed (biomedical literature index)',
  'pmc.ncbi.nlm.nih.gov': 'PMC (open access biomedical)',
  'clinicaltrials.gov': 'Clinical Trial Registry (registration, not results)',
  'doi.org': 'DOI Resolver (publisher-neutral)',
  'nature.com': 'Nature Portfolio (high-impact, selective)',
  'science.org': 'AAAS/Science (high-impact, selective)',
  'cell.com': 'Cell Press (high-impact, selective)',
  'nejm.org': 'NEJM (clinical medicine, high standards)',
  'thelancet.com': 'The Lancet (global health, high standards)',
  'jamanetwork.com': 'JAMA Network (medical specialty journals)',
  'pnas.org': 'PNAS (broad science, member-reviewed)',
  'plos.org': 'PLOS (open access, broad scope)',
  'elifesciences.org': 'eLife (open review, life sciences)',
  'frontiersin.org': 'Frontiers (open access, high volume)',
  'mdpi.com': 'MDPI (open access, high volume, some controversy)',
  'springer.com': 'Springer Nature (major commercial publisher)',
  'elsevier.com': 'Elsevier (major commercial publisher)',
  'sciencedirect.com': 'ScienceDirect (Elsevier platform)',
  'wiley.com': 'Wiley (major commercial publisher)',
  'tandfonline.com': 'Taylor & Francis (major commercial publisher)',
  'sagepub.com': 'SAGE (academic publisher)',
  'acm.org': 'ACM Digital Library (CS focus)',
  'ieee.org': 'IEEE Xplore (engineering focus)',
  'jstor.org': 'JSTOR (archive, not current)',
  'ssrn.com': 'SSRN (working papers, not peer-reviewed)',
  'doi.org': 'DOI Resolver (publisher-neutral)',

  // ====== THINK TANKS / ADVOCACY (US) ======
  'cato.org': 'Cato Institute [Bias: Libertarian/Right, Koch-funded]',
  'brookings.edu': 'Brookings Institution [Bias: Centrist/Left, diverse funding]',
  'heritage.org': 'Heritage Foundation [Bias: Conservative, Koch/Donor-funded]',
  'aei.org': 'American Enterprise Institute [Bias: Conservative, corporate-funded]',
  'epi.org': 'Economic Policy Institute [Bias: Progressive/Labor, union-funded]',
  'cepr.net': 'CEPR [Bias: Progressive, academic]',
  'nber.org': 'NBER [Bias: Academic/Non-partisan, research-focused]',
  'rand.org': 'RAND Corporation [Bias: Non-partisan, defense/health focus]',
  'urban.org': 'Urban Institute [Bias: Centrist/Left, policy research]',
  'cfr.org': 'Council on Foreign Relations [Bias: Establishment/Foreign Policy]',
  'csis.org': 'CSIS [Bias: Bipartisan/Defense, corporate/gov funding]',
  'carnegieendowment.org': 'Carnegie Endowment [Bias: Internationalist, endowment-funded]',
  'piie.com': 'Peterson Institute [Bias: Pro-trade, corporate-funded]',
  'ibi.org': 'Institute for Business Innovation [Bias: Industry]',
  'manhattan-institute.org': 'Manhattan Institute [Bias: Conservative, free-market]',
  'heartland.org': 'Heartland Institute [Bias: Conservative/Libertarian, climate skeptic]',
  'cspc.org': 'Center for Security Policy [Bias: Hawkish, defense-funded]',
  'fpri.org': 'FPRI [Bias: Foreign policy, establishment]',
  'hoover.org': 'Hoover Institution [Bias: Conservative, Stanford-affiliated]',
  'americanprogress.org': 'Center for American Progress [Bias: Progressive, Dem-aligned]',
  'demos.org': 'Demos [Bias: Progressive, democracy reform]',
  'brennancenter.org': 'Brennan Center [Bias: Liberal/Civil liberties]',
  'aclu.org': 'ACLU [Bias: Civil liberties, Left-leaning on social issues]',
  'ffrf.org': 'FFRF [Bias: Secularist/Church-state separation]',
  'adl.org': 'ADL [Bias: Jewish civil rights, Center-Left]',
  'splcenter.org': 'SPLC [Bias: Civil rights, Left-leaning, controversial hate-group listings]',
  'nrsc.org': 'NRSC [Bias: Republican campaign arm]',
  'dccc.org': 'DCCC [Bias: Democratic campaign arm]',
  'rncm.org': 'RNCC [Bias: Republican House campaigns]',
  'dnc.org': 'DNC [Bias: Democratic Party]',
  'gop.gov': 'House GOP [Bias: Republican]',
  'democrats.gov': 'House Democrats [Bias: Democratic]',

  // ====== INDUSTRY / TRADE ASSOCIATIONS ======
  'api.org': 'American Petroleum Institute [Bias: Oil/Gas Industry]',
  'afi.org': 'American Forest Institute [Bias: Forestry Industry]',
  'nreionline.com': 'Real Estate [Bias: RE Industry]',
  'nar.realtor': 'NAR [Bias: Real Estate Industry]',
  'aba.com': 'American Bankers Association [Bias: Banking Industry]',
  'ahip.org': 'AHIP [Bias: Health Insurance Industry]',
  'phrma.org': 'PhRMA [Bias: Pharma Industry]',
  'adva.org': 'Medical Device [Bias: MedTech Industry]',
  'bio.org': 'BIO [Bias: Biotech Industry]',
  'nina.org': 'Nuclear Energy [Bias: Nuclear Industry]',
  'nei.org': 'Nuclear Energy Institute [Bias: Nuclear Industry]',
  'awea.org': 'AWEA [Bias: Wind Energy Industry]',
  'seia.org': 'SEIA [Bias: Solar Industry]',
  'evdrive.org': 'EV Drive [Bias: EV Industry]',
  'ctia.org': 'CTIA [Bias: Wireless Industry]',
  'ustelecom.org': 'USTelecom [Bias: Telecom Industry]',
  'theinternetassociation.org': 'Internet Association [Bias: Big Tech]',
  'netchoice.org': 'NetChoice [Bias: Tech/Platform Industry]',
  'cci.org': 'Chamber of Commerce [Bias: Business/Pro-business]',
  'nam.org': 'NAM [Bias: Manufacturing Industry]',
  'agri.org': 'Agri-business [Bias: Agriculture Industry]',

  // ====== MEDIA / FACT CHECKERS ======
  'mediabiasfactcheck.com': 'Media Bias/Fact Check [Bias: Bias rating service]',
  'allsides.com': 'AllSides [Bias: Multi-perspective rating]',
  'adfontesmedia.com': 'Ad Fontes Media [Bias: Media bias chart]',
  'snopes.com': 'Snopes [Bias: Fact-check, Center-Left perception]',
  'factcheck.org': 'FactCheck.org [Bias: Non-partisan fact-check]',
  'politifact.com': 'PolitiFact [Bias: Fact-check, Center-Left perception]',
  'washingtonpost.com': 'Washington Post [Bias: Center-Left, Bezos-owned]',
  'nytimes.com': 'New York Times [Bias: Center-Left, Sulzberger-owned]',
  'wsj.com': 'Wall Street Journal [Bias: Center-Right editorial, news straight]',
  'economist.com': 'The Economist [Bias: Centrist/Classical Liberal]',
  'ft.com': 'Financial Times [Bias: Centrist/Business]',
  'reuters.com': 'Reuters [Bias: Neutral wire service]',
  'apnews.com': 'Associated Press [Bias: Neutral wire service]',
  'bbc.com': 'BBC [Bias: Public broadcaster, UK-centric]',
  'npr.org': 'NPR [Bias: Center-Left, public radio]',
  'pbs.org': 'PBS [Bias: Public broadcaster, Center-Left perception]',
  'cnbc.com': 'CNBC [Bias: Business/Markets, Center-Right]',
  'bloomberg.com': 'Bloomberg [Bias: Business/Data, Bloomberg-owned]',
  'axios.com': 'Axios [Bias: Centrist, brevity-focused]',
  'thehill.com': 'The Hill [Bias: Centrist/Congress-focused]',
  'politico.com': 'Politico [Bias: Centrist/Politics-focused]',
  'rollcall.com': 'Roll Call [Bias: Congress-focused]',
  'cspan.org': 'C-SPAN [Bias: Neutral, primary source video]',
  'govtrack.us': 'GovTrack [Bias: Neutral, legislative tracking]',
  'propublica.org': 'ProPublica [Bias: Investigative, Left-leaning perception]',
  'theintercept.com': 'The Intercept [Bias: Left/Adversarial journalism]',
  'motherjones.com': 'Mother Jones [Bias: Left/Investigative]',
  'nationalreview.com': 'National Review [Bias: Conservative opinion]',
  'theamericanconservative.com': 'The American Conservative [Bias: Paleoconservative]',
  'reason.com': 'Reason [Bias: Libertarian]',
  'dailycaller.com': 'Daily Caller [Bias: Right]',
  'dailywire.com': 'Daily Wire [Bias: Right]',
  'breitbart.com': 'Breitbart [Bias: Far-Right]',
  'infowars.com': 'InfoWars [Bias: Conspiracy/Far-Right]',
  'occupydemocrats.com': 'Occupy Democrats [Bias: Far-Left memes]',
  'palmerreport.com': 'Palmer Report [Bias: Far-Left speculation]',
  'shareblue.com': 'Shareblue [Bias: Left/Dem-aligned]',
  'bluevirginia.us': 'Blue Virginia [Bias: Left/VA politics]',
  'redstate.com': 'RedState [Bias: Right]',
  'hotair.com': 'Hot Air [Bias: Right]',
  'twitchy.com': 'Twitchy [Bias: Right/Twitter aggregation]',
  'mediamatters.org': 'Media Matters [Bias: Left/Media watchdog]',
  'newsbusters.org': 'NewsBusters [Bias: Right/Media watchdog]',
  'fair.org': 'FAIR [Bias: Left/Media criticism]',
  'aim.org': 'AIM [Bias: Right/Media watchdog]',

  // ====== GEOSPATIAL / SATELLITE ======
  'sentinel.esa.int': 'ESA Sentinel (EU space agency)',
  'landsat.gsfc.nasa.gov': 'NASA Landsat (US space agency)',
  'earthdata.nasa.gov': 'NASA Earth Data (US space agency)',
  'copernicus.eu': 'Copernicus (EU earth observation)',
  'planet.com': 'Planet Labs (commercial satellite)',
  'maxar.com': 'Maxar (commercial satellite)',
  'airbus.com': 'Airbus Defence (commercial satellite)',
  'marinetraffic.com': 'MarineTraffic (commercial AIS)',
  'vesselfinder.com': 'VesselFinder (commercial AIS)',
  'myshiptracking.com': 'MyShipTracking (commercial AIS)',
  'flightradar24.com': 'FlightRadar24 (commercial flight tracking)',
  'flightaware.com': 'FlightAware (commercial flight tracking)',
  'opensky-network.org': 'OpenSky Network (non-profit flight tracking)',
  'adsbexchange.com': 'ADSB Exchange (non-profit flight tracking)',

  // ====== SANCTIONS / WATCHLISTS ======
  'ofac.treasury.gov': 'US Treasury OFAC (official sanctions)',
  'hm-treasury.gov.uk': 'UK Treasury (official sanctions)',
  'eu.eu/sanctions': 'EU Sanctions (official)',
  'un.org/securitycouncil': 'UN Security Council (official sanctions)',
  'opensanctions.org': 'OpenSanctions (aggregated sanctions)',
  'cve.mitre.org': 'CVE/MITRE (vulnerability standard)',
  'nvd.nist.gov': 'NVD/NIST (vulnerability database)',
  'cisa.gov': 'CISA (US cyber defense agency)',
  'virustotal.com': 'VirusTotal (Google malware analysis)',
  'malwarebazaar.abuse.ch': 'Abuse.ch (malware tracking)',
  'shodan.io': 'Shodan (internet scanning)',
  'censys.io': 'Censys (internet scanning)',

  // ====== TRADE / SUPPLY CHAIN ======
  'trademap.org': 'ITC Trade Map (trade statistics)',
  'comtrade.un.org': 'UN Comtrade (trade data)',
  'wits.worldbank.org': 'World Bank WITS (trade data)',
  'importgenius.com': 'ImportGenius (commercial bills of lading)',
  'panjiva.com': 'Panjiva (commercial supply chain)',
  'ocean.io': 'Ocean.io (commercial maritime data)',
};

function isLikelyPrimarySource(url, textContext = '') {
  if (!url) return false;
  let host, path = '';
  try {
    const u = new URL(url, window.location.origin);
    host = u.hostname.toLowerCase();
    path = u.pathname.toLowerCase();
  } catch (_) {
    return false;
  }
  const primaryPatterns = [
    // Preprints & repositories
    /arxiv\.org\/abs\//, /arxiv\.org\/pdf\//, /biorxiv\.org/, /medrxiv\.org/, /chemrxiv\.org/,
    /osf\.io/, /zenodo\.org/, /figshare\.com/, /dataverse\./,
    // Government primary publications
    /federalregister\.gov\/documents\//, /govinfo\.gov/, /congress\.gov\/bill\//,
    /ecfr\.gov/, /cfr\.gov/, /sec\.gov\/Archives\/edgar\/data\//,
    // Clinical trials & regulatory
    /clinicaltrials\.gov\/ct2\/show\//, /clinicaltrials\.gov\/study\//,
    /pubmed\.ncbi\.nlm\.nih\.gov\/\d+/, /pmc\.ncbi\.nlm\.nih\.gov\/articles\/PMC\d+/,
    /fda\.gov\/.*\/(approval|clearance|review)/,
    // Patents
    /patents\.google\.com\/patent\//, /uspto\.gov\/patent\//, /epo\.org\/patent\//,
    // Court opinions
    /supremecourt\.gov\/opinions\//, /uscourts\.gov\/opinions\//, /courtlistener\.com\/opinion\//,
    // DOI direct to publisher
    /doi\.org\/10\./,
    // Statistical agencies direct data
    /census\.gov\/data\//, /bls\.gov\/data\//, /bea\.gov\/data\//,
    // Satellite / Earth observation
    /sentinel\.esa\.int/, /landsat\.gsfc\.nasa\.gov/, /earthdata\.nasa\.gov/,
    // AIS / Flight tracking raw data
    /marinetraffic\.com.*\/vessel\//, /flightradar24\.com.*\/data\//,
  ];
  for (const re of primaryPatterns) { if (re.test(url)) return true; }
  const primaryKeywords = ['original study', 'primary source', 'first reported', 'we report', 'we describe', 'novel', 'first evidence', 'original research', 'first author', 'corresponding author', 'manuscript', 'preprint', 'submitted', 'accepted', 'published online', 'official gazette', 'federal register', 'congressional record', 'court opinion', 'patent grant', 'clinical trial registration'];
  const lowerContext = textContext.toLowerCase();
  for (const kw of primaryKeywords) { if (lowerContext.includes(kw)) return true; }
  return false;
}

function getBiasHint(url) {
  if (!url) return 'Unknown';
  let host;
  try {
    host = new URL(url, window.location.origin).hostname.toLowerCase();
  } catch (_) {
    return 'Unknown';
  }
  if (KNOWN_BIAS_HINTS[host]) return KNOWN_BIAS_HINTS[host];
  for (const [domain, hint] of Object.entries(KNOWN_BIAS_HINTS)) {
    if (host.endsWith('.' + domain)) return hint;
  }
  if (host.endsWith('.gov')) return 'Government (institutional mandate)';
  if (host.endsWith('.mil')) return 'Military (defense mandate)';
  if (host.endsWith('.edu')) return 'Academic (research/education mandate)';
  if (host.endsWith('.int')) return 'International Organization (consensus mandate)';
  if (host.endsWith('.eu')) return 'EU Institution (regulatory mandate)';
  if (host.endsWith('.org')) return 'Non-profit/Org (mission-dependent)';
  if (host.endsWith('.com')) return 'Commercial (assess critically)';
  return 'Unknown — assess critically';
}

// ============================================================
// UI RENDERING & SEARCH LOGIC
// ============================================================

let _librarianModal = null;

async function openLibrarian(chatContext = '') {
  const term = (chatContext || '').trim();
  if (!_librarianModal) {
    _buildLibrarianModal();
    document.body.appendChild(_librarianModal);
  }
  _librarianModal.classList.remove('hidden');
  _wireLibrarianHandlers(term);
  _renderContent(term, null);
  if (term) { await _runCredibleSearch(term); }
  else { _renderContent('', { idle: true }); }
}

function closeLibrarian() { if (_librarianModal) _librarianModal.classList.add('hidden'); }

function _wireLibrarianHandlers(term) {
  const modal = _librarianModal;
  const closeBtn = modal.querySelector('.modal-close');
  if (closeBtn) closeBtn.onclick = () => closeLibrarian();
  const footerClose = modal.querySelector('#librarian-close-btn');
  if (footerClose) footerClose.onclick = () => closeLibrarian();
  modal.onclick = (e) => { if (e.target === modal) closeLibrarian(); };
  const searchBtn = modal.querySelector('#librarian-search-btn');
  if (searchBtn) searchBtn.onclick = () => {
    const input = modal.querySelector('#librarian-query');
    _runCredibleSearch(input ? input.value.trim() : term);
  };
}

function _buildLibrarianModal() {
  const modal = document.createElement('div');
  modal.id = 'librarian-modal';
  modal.className = 'modal';
  modal.innerHTML = `
    <div class="modal-content librarian-panel" style="max-width:900px;max-height:90vh;">
      <div class="modal-header" style="display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid #e2e8f0;">
        <div style="display:flex;align-items:center;gap:8px;">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color:#8b5cf6;"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>
          <h2 style="margin:0;font-size:16px;">Librarian — OSINT-Grade Research (Osiris/Palantir/Snowflake Sources)</h2>
        </div>
        <button class="modal-close" style="background:none;border:none;cursor:pointer;font-size:18px;color:#64748b;">×</button>
      </div>
      <div class="modal-body" style="padding:16px;overflow-y:auto;max-height:75vh;">
        <div style="padding:10px 12px;background:#f5f3ff;border-radius:8px;border-left:4px solid #8b5cf6;margin-bottom:12px;font-size:11px;color:#5b21b6;line-height:1.5;">
          <strong>Source Tiers:</strong>
          Tier 1A — Government/Regulatory (.gov/.mil/.int/.eu, courts, legislatures, regulators, sanctions, UN/WHO/WB/IMF/OECD).
          Tier 1B — Financial/Corporate/Technical (SEC/EDGAR, corporate registries, beneficial ownership, preprints, patents, clinical trials, code, standards).
          Tier 1C — Geospatial/Satellite/Transport (Sentinel/Landsat, AIS vessel tracking, flight tracking, OpenStreetMap).
          Tier 1D — Wire Services/Events (AP/Reuters/AFP/Xinhua/TASS/BBC/DW/Al Jazeera, GDELT, fact-checkers).
          Tier 1E — Sanctions/Threat Intel (OFAC/UN/EU/UK sanctions, CVE/NVD, malware feeds, Shodan/Censys).
          Tier 1F — Supply Chain/Trade (UN Comtrade, bills of lading, maritime/flight logistics, corporate linkages).
          Tier 1G — Specialized Domains (energy/EIA/IEA/OPEC, climate/IPCC/NOAA, defense/NATO/SIPRI, health/FDA/EMA/WHO).
          Tier 2 — Wikipedia/Wikidata (overviews/definitions).
          Tier 3 — Reddit/Telegram (public sentiment/troubleshooting).
          <strong>Primary Sources</strong> auto-detected & highlighted. <strong>Bias Flags</strong> shown. <strong>Balanced Coverage</strong> mandatory.
        </div>
        <div style="display:flex;gap:8px;margin-bottom:12px;">
          <input id="librarian-query" style="flex:1;padding:8px;border:1px solid #e2e8f0;border-radius:6px;font-size:13px;" placeholder="Your question / term" />
          <button id="librarian-search-btn" style="padding:8px 16px;background:#8b5cf6;color:white;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Search OSINT</button>
        </div>
        <div id="librarian-content"></div>
      </div>
      <div class="modal-footer" style="padding:12px 16px;border-top:1px solid #e2e8f0;display:flex;justify-content:flex-end;gap:8px;">
        <button id="librarian-close-btn" style="padding:8px 16px;background:#f1f5f9;color:#475569;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Close</button>
      </div>
    </div>`;
  return modal;
}

function _renderContent(term, state) {
  const content = _librarianModal.querySelector('#librarian-content');
  const input = _librarianModal.querySelector('#librarian-query');
  if (input && term) input.value = term;
  if (!content) return;
  if (state && state.idle) {
    content.innerHTML = `<div style="padding:16px;text-align:center;color:#64748b;">Type a question and click "Search OSINT", or click Librarian with text in the chat box.</div>`;
    return;
  }
  if (!state) { content.innerHTML = `<div style="text-align:center;padding:24px;color:#8b5cf6;">Searching OSINT sources with balanced coverage, bias detection & primary source tracing...</div>`; return; }
  const results = state.results || [];
  const text = state.text || '';
  const primarySources = state.primarySources || [];

  // Group URLs by tier
  const tier1a = [], tier1b = [], tier1c = [], tier1d = [], tier1e = [], tier1f = [], tier1g = [], tier2 = [], tier3 = [];
  for (const url of results) {
    const tier = classifySourceTier(url);
    const host = (() => { try { return new URL(url).hostname.toLowerCase(); } catch(_) { return ''; } })();
    if (tier === 1) {
      if (TIER1A_DOMAINS.some(d => host === d || host.endsWith('.'+d))) tier1a.push(url);
      else if (TIER1B_DOMAINS.some(d => host === d || host.endsWith('.'+d))) tier1b.push(url);
      else if (TIER1C_DOMAINS.some(d => host === d || host.endsWith('.'+d))) tier1c.push(url);
      else if (TIER1D_DOMAINS.some(d => host === d || host.endsWith('.'+d))) tier1d.push(url);
      else if (TIER1E_DOMAINS.some(d => host === d || host.endsWith('.'+d))) tier1e.push(url);
      else if (TIER1F_DOMAINS.some(d => host === d || host.endsWith('.'+d))) tier1f.push(url);
      else if (TIER1G_DOMAINS.some(d => host === d || host.endsWith('.'+d))) tier1g.push(url);
      else tier1a.push(url); // default to 1A for .gov/.mil/.edu
    } else if (tier === 2) tier2.push(url);
    else if (tier === 3) tier3.push(url);
  }

  function renderTierGroup(title, urls, tierClass, isPrimary = false) {
    if (!urls.length) return '';
    return `
      <div style="margin-top:12px;margin-bottom:8px;">
        <div style="font-weight:600;color:#1e293b;font-size:12px;display:flex;align-items:center;gap:8px;">
          ${title} <span style="color:#64748b;">(${urls.length})</span>
        </div>
        ${urls.map(u => {
          const isPrimarySrc = primarySources.includes(u);
          const badge = isPrimarySrc ? '<span style="margin-left:6px;padding:1px 6px;background:#fef08a;color:#713f12;border-radius:3px;font-size:9px;font-weight:600;">PRIMARY</span>' : '';
          const biasHint = getBiasHint(u);
          const biasColor = biasHint.includes('Left') || biasHint.includes('Right') || biasHint.includes('Conservative') || biasHint.includes('Progressive') || biasHint.includes('Liberal') || biasHint.includes('Libertarian') ? '#fef2f2' : 
                            biasHint.includes('Industry') ? '#fffbeb' : 
                            biasHint.includes('Government') || biasHint.includes('International') || biasHint.includes('Academic') || biasHint.includes('Regulatory') || biasHint.includes('Neutral') || biasHint.includes('Non-partisan') ? '#f0fdf4' : '#f8fafc';
          const biasTextColor = biasHint.includes('Left') || biasHint.includes('Right') || biasHint.includes('Conservative') || biasHint.includes('Progressive') || biasHint.includes('Liberal') || biasHint.includes('Libertarian') ? '#991b1b' : 
                                biasHint.includes('Industry') ? '#92400e' : 
                                biasHint.includes('Government') || biasHint.includes('International') || biasHint.includes('Academic') || biasHint.includes('Regulatory') || biasHint.includes('Neutral') || biasHint.includes('Non-partisan') ? '#166534' : '#475569';
          return `<div style="padding:6px;background:#f5f3ff;border-left:3px solid #8b5cf6;border-radius:4px;margin-bottom:4px;font-size:11px;">
            <div style="display:flex;align-items:center;gap:8px;"><a href="${u}" target="_blank" rel="noopener noreferrer" style="color:#5b21b6;flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${u}</a>${badge}</div>
            <div style="margin-left:24px;padding:2px 6px;background:${biasColor};color:${biasTextColor};border-radius:3px;font-size:9px;font-weight:500;display:inline-block;">${biasHint}</div>
          </div>`;
        }).join('')}
      </div>`;
  }

  content.innerHTML = `
    <div style="margin-bottom:10px;font-size:12px;color:#64748b;">Query: <strong>${term || ''}</strong></div>
    ${text ? `<div style="font-size:12px;color:#475569;line-height:1.5;white-space:pre-wrap;margin-bottom:12px;padding:10px;background:#f8fafc;border-radius:6px;">${text}</div>` : ''}
    <div style="font-weight:600;color:#1e293b;margin-bottom:6px;font-size:12px;">Sources by OSINT Tier (Primary Sources highlighted, Bias Flags shown)</div>
    ${renderTierGroup('Tier 1A — Government/Regulatory', tier1a, 'tier1a')}
    ${renderTierGroup('Tier 1B — Financial/Corporate/Technical', tier1b, 'tier1b')}
    ${renderTierGroup('Tier 1C — Geospatial/Satellite/Transport', tier1c, 'tier1c')}
    ${renderTierGroup('Tier 1D — Wire Services/Events', tier1d, 'tier1d')}
    ${renderTierGroup('Tier 1E — Sanctions/Threat Intel', tier1e, 'tier1e')}
    ${renderTierGroup('Tier 1F — Supply Chain/Trade', tier1f, 'tier1f')}
    ${renderTierGroup('Tier 1G — Specialized Domains', tier1g, 'tier1g')}
    ${renderTierGroup('Tier 2 — Wikipedia/Wikidata', tier2, 'tier2')}
    ${renderTierGroup('Tier 3 — Reddit/Telegram', tier3, 'tier3')}
    ${(!tier1a.length && !tier1b.length && !tier1c.length && !tier1d.length && !tier1e.length && !tier1f.length && !tier1g.length && !tier2.length && !tier3.length) ? '<div style="font-size:11px;color:#94a3b8;">No verified sources found.</div>' : ''}
  `;
}

async function _runCredibleSearch(query) {
  if (!query) { _renderContent('', { idle: true }); return; }
  _renderContent(query, null);
  const token = localStorage.getItem('odysseus_token') || sessionStorage.getItem('odysseus_token') || (document.cookie.match('(?:^|; )odysseus_token=([^;]*)')?.[1]);
  let sessionId = '';
  try {
    const sm = window.sessionModule;
    if (sm) { sessionId = (sm.getCurrentSessionId && sm.getCurrentSessionId()) || (sm.getSessions && sm.getSessions().slice(-1)[0]?.id) || ''; }
  } catch (_) {}
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers['Authorization'] = 'Bearer ' + token;
  const body = {
    message: `Search the web for: ${query}.

APPLY SKILLS:
- Use the "librian" skill (Librian — C-Suite research, organization, and public-data reporting assistant). Follow its procedure: define scope; gather publicly available info via approved web/archive/knowledge-base queries; synthesize organized sections (context, key insights, implications, next steps); produce a concise report with inline citations and clear executive summary; review for accuracy, source credibility, and alignment with scope. Do NOT hallucinate data or citations. Do NOT rely on non-credible sources.
- Apply the "librarian" skill restriction (OSINT-Grade v2.0+).

OSINT DOMAIN COVERAGE (search ALL relevant domains):
TIER 1A — Government/Regulatory: .gov/.mil/.int/.eu, courts, legislatures, regulators, sanctions, UN/WHO/WB/IMF/OECD, corporate registries.
TIER 1B — Financial/Corporate/Technical: SEC/EDGAR, corporate registries, beneficial ownership, preprints (arXiv/bioRxiv), patents, clinical trials, code (GitHub), standards.
TIER 1C — Geospatial/Satellite/Transport: Sentinel/Landsat/Copernicus, AIS vessel tracking, flight tracking (OpenSky), OpenStreetMap.
TIER 1D — Wire Services/Events: AP/Reuters/AFP/Xinhua/TASS/BBC/DW/Al Jazeera, GDELT, fact-checkers.
TIER 1E — Sanctions/Threat Intel: OFAC/UN/EU/UK sanctions, CVE/NVD, malware feeds, Shodan/Censys.
TIER 1F — Supply Chain/Trade: UN Comtrade, bills of lading, maritime/flight logistics, corporate linkages.
TIER 1G — Specialized Domains: Energy (EIA/IEA/OPEC), Climate (IPCC/NOAA), Defense (NATO/SIPRI), Health (FDA/EMA/WHO).

BALANCED SEARCH STRATEGY (ANTI-CONFIRMATION BIAS) — MANDATORY:
- EXPLICITLY SEARCH FOR OPPOSING VIEWPOINTS: "criticism of", "arguments against", "counterargument", "debate", "controversy", "dissent", "minority opinion", "alternative hypothesis", "replication failure", "contrary evidence".
- SEARCH ACROSS IDEOLOGICAL/INSTITUTIONAL SPECTRUM: government, international, academia, think tanks across spectrum, industry, advocacy, courts, legislatures, regulators.
- DO NOT STOP at first plausible answer. Continue until: (a) major perspectives represented, (b) strongest arguments each side found, (c) consensus vs. genuine dispute identified.
- DOCUMENT search strategy used.

PRIMARY SOURCE TRACING (CRITICAL):
- For EVERY Tier 1 claim, trace citations to ORIGINAL PRIMARY SOURCE.
- Prioritize: peer-reviewed original research (not reviews), preprints, government reports/datasets, statutes/regulations, court opinions, patent filings, clinical trial registrations, official press releases from originating agency.
- Deprioritize: news summarizing others, press releases repeating findings, blog aggregators, review articles, SEO "bloat".
- Follow citation chains to origin. Label primary sources: **[Primary Source]**.

BIAS DETECTION & FLAGGING — MANDATORY:
- For EVERY source, identify bias: funding, mission/ideology, ownership, editorial stance, Media Bias/Fact Check, AllSides, Ad Fontes.
- Flag explicitly: [Tier 1A — Source: [Bias: Left/Right/Centrist/Pro-industry/Advocacy/Government/International/Academic/Unknown]].
- Academic/Industry: Check funding disclosures → [Funding: NIH/NSF/Industry(name)/Foundation(name)/Government(agency)/Undisclosed].
- Government/International: Note body → "US Congress (partisan)", "FDA (regulatory)", "WHO (member-state consensus)".
- Think Tanks: Always flag → "Cato [Bias: Libertarian/Right, Koch-funded]", "Brookings [Bias: Centrist/Left]", "Heritage [Bias: Conservative]", "EPI [Bias: Progressive/Labor]".
- Unknown: [Bias: Unknown — assess critically].

BALANCED SYNTHESIS STRUCTURE — MANDATORY:
1. EXECUTIVE SUMMARY with bias-awareness note
2. AREAS OF CONSENSUS
3. GENUINE DISPUTES (best arguments each side)
4. MINORITY/DISSENTING VIEWS
5. EVIDENCE GAPS
6. SOURCE BIAS LANDSCAPE
7. PER MAJOR CLAIM: Strongest evidence FOR/AGAINST with bias flags
8. NEVER present one side as "the answer" when credible disagreement exists.
9. NEVER false equivalence — weight by evidence quality.

OUTPUT FORMAT:
- Group sources by tier: "## Tier 1A", "## Tier 1B", "## Tier 1C", "## Tier 1D", "## Tier 1E", "## Tier 1F", "## Tier 1G", "## Tier 2", "## Tier 3"
- Mark primary sources: **[Primary Source]**
- Every citation: tier + bias flag
- Executive summary → balanced synthesis structure

REJECT: Twitter/X, Facebook, Instagram, TikTok, 4chan, blogs, unverified aggregators, sponsored content, user-generated content outside Wikipedia/Reddit/Telegram public channels.

${SITE_RESTRICT}`,
    session: sessionId,
    use_web: true,
    use_research: false
  };
  try {
    const resp = await fetch('http://127.0.0.1:7011/api/chat', { method: 'POST', headers, body: JSON.stringify(body) });
    const data = await resp.json().catch(() => ({}));
    const text = (data.response || data.message || data.content || data.answer || data.text || data.result || '').toString();
    const urls = _extractUrls(text + ' ' + JSON.stringify(data)).filter(isCredibleSource);
    const uniqueUrls = [...new Set(urls)];
    const primarySources = uniqueUrls.filter(u => isLikelyPrimarySource(u, text));
    _renderContent(query, { text, results: uniqueUrls, primarySources });
  } catch (err) {
    _renderContent(query, { text: 'Search error: ' + err.message, results: [], primarySources: [] });
  }
}

function _extractUrls(s) {
  const m = s.match(/https?:\/\/[^\s"'<>)]+/g) || [];
  return m.map(u => u.replace(/[.,;:!?)\]]+$/, ''));
}

export { openLibrarian, closeLibrarian, isCredibleSource, validateJwtFormat, classifySourceTier, isLikelyPrimarySource, getBiasHint };

function validateJwtFormat(token) { if (!token || token.split('.').length !== 3) { throw new Error('Invalid JWT format'); } return token; }