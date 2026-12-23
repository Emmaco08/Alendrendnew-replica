"""
PSG Global Media — BBC-Style Expanded Section & Sub-Topic Architecture.

Powers:
1. Clean single-row section sub-navigation bars on /category/<slug> and /topic/<slug>
   (NEVER duplicating the global primary category navbar).
2. Dedicated BBC-style topic fronts (/topic/<slug>) for every dropdown item in the
   menu drawer and section sub-nav — zero search box, authentic 1:2:1 BBC category layout.
3. Smart multi-keyword + parent-desk article matching so newly expanded BBC sections
   (Africa, Culture, Earth, Travel, Opinion) and every sub-topic are rich from day one.
"""

from __future__ import annotations

from sqlalchemy import String, cast, or_


# Expanded BBC-aligned Category Blueprint (used for clean ordering & seeding in Neon DB)
BBC_EXPANDED_CATEGORIES: list[dict] = [
    {'name': 'News', 'slug': 'news', 'description': 'Breaking Nigerian, African, and international news dispatches.', 'color': '#BB1919', 'sort_order': 1},
    {'name': 'Politics', 'slug': 'politics', 'description': 'Governance, Aso Rock, National Assembly, 2027 elections, and global diplomacy.', 'color': '#000000', 'sort_order': 2},
    {'name': 'Business', 'slug': 'business', 'description': 'Nigerian economy, CBN, global markets, oil & gas, banking, and enterprise.', 'color': '#000000', 'sort_order': 3},
    {'name': 'World', 'slug': 'world', 'description': 'International headlines across Europe, the Americas, Middle East, and Asia.', 'color': '#000000', 'sort_order': 4},
    {'name': 'Africa', 'slug': 'africa', 'description': 'Pan-African reporting across West, East, North, and Southern Africa.', 'color': '#000000', 'sort_order': 5},
    {'name': 'Sports', 'slug': 'sports', 'description': 'Super Eagles, Premier League, Champions League, AFCON, boxing, and athletics.', 'color': '#000000', 'sort_order': 6},
    {'name': 'Technology', 'slug': 'technology', 'description': 'Artificial intelligence, cybersecurity, fintech, telecoms, and digital innovation.', 'color': '#000000', 'sort_order': 7},
    {'name': 'Entertainment', 'slug': 'entertainment', 'description': 'Afrobeats, Nollywood, cinema, streaming, music, and celebrity culture.', 'color': '#000000', 'sort_order': 8},
    {'name': 'Culture', 'slug': 'culture', 'description': 'Arts, books, heritage, design, film criticism, and contemporary society.', 'color': '#000000', 'sort_order': 9},
    {'name': 'Earth', 'slug': 'earth', 'description': 'Climate, environment, clean energy, wildlife, and extreme weather reporting.', 'color': '#000000', 'sort_order': 10},
    {'name': 'Security', 'slug': 'security', 'description': 'National defence, policing, justice, anti-corruption, and public safety.', 'color': '#000000', 'sort_order': 11},
    {'name': 'Videos', 'slug': 'videos', 'description': 'Broadcast video reports, eyewitness dispatches, and explainer clips.', 'color': '#000000', 'sort_order': 12},
    {'name': 'Health', 'slug': 'health', 'description': 'Public health, medicine, wellness, hospital policy, and global health.', 'color': '#000000', 'sort_order': 13},
    {'name': 'Science', 'slug': 'science', 'description': 'Space exploration, scientific breakthroughs, biotech, and research.', 'color': '#000000', 'sort_order': 14},
    {'name': 'Education', 'slug': 'education', 'description': 'Universities, ASUU, WAEC, JAMB, scholarships, and education reform.', 'color': '#000000', 'sort_order': 15},
    {'name': 'Travel', 'slug': 'travel', 'description': 'Destinations across Nigeria, Africa, and the world, plus food and hospitality.', 'color': '#000000', 'sort_order': 16},
    {'name': 'Opinion', 'slug': 'opinion', 'description': 'In-depth editorial analysis, columns, features, and sharp perspectives.', 'color': '#000000', 'sort_order': 17},
    {'name': 'Blog', 'slug': 'blog', 'description': 'Newsroom explainers, guides, and community commentary.', 'color': '#000000', 'sort_order': 18},
]


# BBC-Style Curated Sub-Topics per Parent Section (each links to clean /topic/<slug> — NO search box!)
SECTION_SUBTOPICS: dict[str, list[dict]] = {
    'news': [
        {'slug': 'nigeria-news', 'name': 'Nigeria', 'parent': 'news', 'desc': 'Top national stories from Lagos, Abuja, and all 36 states.', 'keywords': ['nigeria', 'nigerian', 'lagos', 'abuja', 'tinubu', 'federal government', 'kano', 'rivers', 'oyo', 'enugu']},
        {'slug': 'africa-news', 'name': 'Africa', 'parent': 'news', 'desc': 'Major news and developments across the African continent.', 'keywords': ['africa', 'african', 'kenya', 'uganda', 'ghana', 'south africa', 'chad', 'sudan', 'ecowas', 'ethiopia', 'drc', 'congo']},
        {'slug': 'breaking-dispatches', 'name': 'Breaking News', 'parent': 'news', 'desc': 'Urgent high-impact developments as they unfold.', 'keywords': ['breaking', 'explosion', 'emergency', 'protest', 'collapse', 'crisis', 'attack', 'verdict', 'subversion'], 'prefer_breaking': True},
        {'slug': 'economy-cost-of-living', 'name': 'Cost of Living', 'parent': 'news', 'desc': 'Inflation, fuel prices, salaries, naira, and household economics.', 'keywords': ['inflation', 'salary', 'naira', 'fuel price', 'minimum wage', 'cost of living', 'interest rate', 'food price', 'electricity', 'power grid']},
        {'slug': 'courts-and-justice', 'name': 'Courts & Justice', 'parent': 'news', 'desc': 'Supreme Court, EFCC trials, policing, and rule of law.', 'keywords': ['supreme court', 'high court', 'judge', 'trial', 'efcc', 'police', 'arrest', 'sentenced', 'lawyer', 'subversion', 'fraud']},
        {'slug': 'investigations-explainers', 'name': 'In-Depth', 'parent': 'news', 'desc': 'Long-form investigations, analysis, and special reports.', 'keywords': ['investigation', 'analysis', 'exclusive', 'probe', 'audit', 'findings'], 'prefer_features': True},
    ],
    'politics': [
        {'slug': 'presidency-aso-rock', 'name': 'Presidency & Aso Rock', 'parent': 'politics', 'desc': 'Presidential directives, cabinet decisions, and federal policy.', 'keywords': ['tinubu', 'presidency', 'aso rock', 'federal executive', 'minister', 'onanuga', 'shettima', 'president']},
        {'slug': '2027-elections-inec', 'name': '2027 Elections & INEC', 'parent': 'politics', 'desc': 'Road to 2027, INEC updates, party primaries, and campaign moves.', 'keywords': ['2027', 'election', 'inec', 'voter', 'ballot', 'campaign', 'atiku', 'peter obi', 'oysiec', 'primaries']},
        {'slug': 'national-assembly', 'name': 'National Assembly', 'parent': 'politics', 'desc': 'Senate and House of Representatives bills, hearings, and debates.', 'keywords': ['senate', 'senator', 'lawmaker', 'house of representatives', 'national assembly', 'parliament', 'congress', 'legislation']},
        {'slug': 'state-governors', 'name': 'State Governors', 'parent': 'politics', 'desc': 'Governance, budgets, and politics across Nigeria’s 36 states.', 'keywords': ['governor', 'state government', 'lagos state', 'enugu', 'rivers state', 'kano state', 'ogun state', 'oyo state', 'kaduna', 'mbah', 'fubara']},
        {'slug': 'political-parties', 'name': 'Political Parties', 'parent': 'politics', 'desc': 'APC, PDP, ADC, Labour Party, coalitions, and defections.', 'keywords': [' apc ', ' pdp ', ' adc ', 'labour party', 'coalition', 'opposition', 'party convention', 'defection']},
        {'slug': 'foreign-policy', 'name': 'Foreign Policy', 'parent': 'politics', 'desc': 'Diplomacy, bilateral relations, ECOWAS, AU, and UN summits.', 'keywords': ['foreign minister', 'diplomat', 'embassy', 'summit', 'g20', 'united nations', 'treaty', 'sanctions', 'nato']},
    ],
    'business': [
        {'slug': 'nigerian-economy-cbn', 'name': 'Nigerian Economy & CBN', 'parent': 'business', 'desc': 'Central Bank of Nigeria policy, naira, GDP, and fiscal reforms.', 'keywords': ['cbn', 'central bank', 'naira', 'economy', 'economic', 'faac', 'revenue', 'inflation', 'gdp', 'interest rate', 'fiscal', 'budget', 'monetary', 'forex']},
        {'slug': 'global-markets', 'name': 'Global Markets', 'parent': 'business', 'desc': 'Wall Street, global stocks, retail data, tariffs, and central banks.', 'keywords': ['market', 'stock', 'shares', 'wall street', 'retail', 'earnings', 'tariff', 'investor', 'bloomberg', 'dollar', 'interest rate', 'central bank']},
        {'slug': 'energy-oil-gas', 'name': 'Energy, Oil & Gas', 'parent': 'business', 'desc': 'NNPC, Dangote Refinery, OPEC, crude oil, power grid, and gas.', 'keywords': ['crude oil', 'natural gas', 'nnpc', 'dangote', 'refinery', 'opec', 'petrol', 'fuel', 'power grid', 'electricity', 'energy']},
        {'slug': 'banking-fintech', 'name': 'Banking & Fintech', 'parent': 'business', 'desc': 'Commercial banks, virtual assets, digital payments, and lending.', 'keywords': ['banking', 'commercial bank', 'central bank', 'fintech', 'deposit', 'virtual asset', 'crypto', 'payment', 'loan', 'credit', 'cbn']},
        {'slug': 'tech-of-business', 'name': 'Tech of Business', 'parent': 'business', 'desc': 'How AI, telecoms, chips, and software are reshaping industry.', 'keywords': ['artificial intelligence', 'telecom', 'airtel', 'mtn', 'micron', 'semiconductor', 'startup', 'cloud computing', 'software', 'fintech']},
        {'slug': 'work-personal-finance', 'name': 'Work & Finance', 'parent': 'business', 'desc': 'Salaries, taxes, pensions, jobs, and everyday financial decisions.', 'keywords': ['salary', 'salaries', 'worker', 'tax reform', 'pension', 'employment', 'jobs', 'consumer', 'household', 'cost of living']},
    ],
    'world': [
        {'slug': 'uk-and-europe', 'name': 'UK & Europe', 'parent': 'world', 'desc': 'Westminster, Britain, EU politics, and breaking European news.', 'keywords': ['britain', 'british', 'london', 'downing street', 'europe', 'european', 'ukraine', 'russia', 'serbia', 'france', 'germany', 'westminster']},
        {'slug': 'us-and-canada', 'name': 'US & Canada', 'parent': 'world', 'desc': 'White House, US Congress, American economy, and North America.', 'keywords': ['united states', 'trump', 'vance', 'washington', 'american', 'white house', 'congress', 'canada', 'democrat', 'republican', 'texas']},
        {'slug': 'middle-east', 'name': 'Middle East', 'parent': 'world', 'desc': 'Israel, Gaza, Iran, Gulf states, and regional diplomacy.', 'keywords': ['israel', 'gaza', 'iran', 'middle east', 'netanyahu', 'palestin', 'saudi', 'syria', 'lebanon', 'ceasefire']},
        {'slug': 'asia-pacific', 'name': 'Asia-Pacific', 'parent': 'world', 'desc': 'China, India, Japan, South Korea, and Indo-Pacific affairs.', 'keywords': ['china', 'chinese', 'india', 'indian', 'japan', 'japanese', 'korea', 'taiwan', 'asia', 'pakistan', 'australia']},
        {'slug': 'global-diplomacy', 'name': 'Global Diplomacy', 'parent': 'world', 'desc': 'United Nations, G20, NATO, international treaties, and aid.', 'keywords': ['united nations', 'g20', 'nato', 'international', 'summit', 'humanitarian', 'refugee', 'treaty', 'diplomacy']},
    ],
    'africa': [
        {'slug': 'west-africa-ecowas', 'name': 'West Africa & ECOWAS', 'parent': 'africa', 'desc': 'Nigeria, Ghana, Senegal, Sahel states, and ECOWAS affairs.', 'keywords': ['ghana', 'ecowas', 'chad', 'niger', 'mali', 'senegal', 'benin', 'west africa', 'cameroon', 'nigeria']},
        {'slug': 'east-africa', 'name': 'East Africa', 'parent': 'africa', 'desc': 'Kenya, Uganda, Tanzania, Ethiopia, and Horn of Africa coverage.', 'keywords': ['kenya', 'uganda', 'tanzania', 'ethiopia', 'rwanda', 'somalia', 'sudan', 'east africa', 'nairobi', 'kampala']},
        {'slug': 'southern-africa', 'name': 'Southern Africa', 'parent': 'africa', 'desc': 'South Africa, Zimbabwe, Zambia, and SADC developments.', 'keywords': ['south africa', 'zimbabwe', 'zambia', 'botswana', 'namibia', 'angola', 'johannesburg', 'drc', 'congo']},
        {'slug': 'north-africa', 'name': 'North Africa', 'parent': 'africa', 'desc': 'Egypt, Morocco, Algeria, Tunisia, and Libya.', 'keywords': ['egypt', 'morocco', 'algeria', 'tunisia', 'libya', 'cairo', 'north africa']},
        {'slug': 'african-economy', 'name': 'African Economy', 'parent': 'africa', 'desc': 'AfCFTA trade, infrastructure, currencies, and investment across Africa.', 'keywords': ['african economy', 'afcfta', 'copper', 'mining', 'naira', 'crude oil', 'telecom', 'investment', 'afdb', 'central bank']},
    ],
    'sports': [
        {'slug': 'nigerian-football', 'name': 'Nigerian Football', 'parent': 'sports', 'desc': 'Super Eagles, Super Falcons, NPFL, NFF, and Nigerian stars abroad.', 'keywords': ['super eagles', 'nff', 'npfl', 'osimhen', 'lookman', 'afcon', 'super falcons', 'nigeria football']},
        {'slug': 'premier-league', 'name': 'Premier League', 'parent': 'sports', 'desc': 'Arsenal, Liverpool, Chelsea, Man City, Man Utd, and English football.', 'keywords': ['premier league', 'arsenal', 'arteta', 'liverpool', 'chelsea', 'manchester', 'tottenham', 'pochettino', 'football']},
        {'slug': 'champions-league-europe', 'name': 'European Football', 'parent': 'sports', 'desc': 'UEFA Champions League, La Liga, Serie A, and continental transfers.', 'keywords': ['champions league', 'milan', 'real madrid', 'barcelona', 'bayern', 'juventus', 'serie a', 'la liga', 'uefa']},
        {'slug': 'cricket-tennis-golf', 'name': 'Cricket & Tennis', 'parent': 'sports', 'desc': 'Test cricket, Grand Slam tennis, and international tours.', 'keywords': ['cricket', 'joe root', 'century', 'tennis', 'wimbledon', 'golf', 'test match']},
        {'slug': 'boxing-athletics', 'name': 'Boxing & Athletics', 'parent': 'sports', 'desc': 'World heavyweight boxing, Olympics, track & field, and NBA.', 'keywords': ['boxing', 'heavyweight', 'olympic', 'athletics', 'nba', 'basketball', 'marathon', 'world cup']},
    ],
    'technology': [
        {'slug': 'ai-and-future-tech', 'name': 'AI & Future Tech', 'parent': 'technology', 'desc': 'Artificial intelligence models, regulation, robotics, and automation.', 'keywords': ['artificial intelligence', ' ai ', 'anthropic', 'openai', 'chatgpt', 'claude', 'chatbot', 'algorithm', 'nvidia', 'semiconductor', 'robotics']},
        {'slug': 'cybersecurity', 'name': 'Cybersecurity', 'parent': 'technology', 'desc': 'Cyber-attacks, data breaches, digital privacy, and online safety.', 'keywords': ['cyber', 'hacker', 'hacking', 'data breach', 'ransomware', 'malware', 'phishing', 'digital privacy', 'online safety']},
        {'slug': 'startups-and-fintech', 'name': 'Startups & Fintech', 'parent': 'technology', 'desc': 'African & global startups, venture capital, and digital finance.', 'keywords': ['startup', 'fintech', 'crypto', 'virtual asset', 'venture capital', 'tech funding', 'digital payment']},
        {'slug': 'telecoms-mobile', 'name': 'Telecoms & Mobile', 'parent': 'technology', 'desc': 'Airtel, MTN, 5G networks, smartphones, and broadband connectivity.', 'keywords': ['telecom', 'airtel', 'mtn', '5g', 'smartphone', 'iphone', 'android', 'broadband', 'starlink', 'apple', 'google']},
    ],
    'entertainment': [
        {'slug': 'afrobeats-music', 'name': 'Afrobeats & Music', 'parent': 'entertainment', 'desc': 'Nigerian Afrobeats, global tours, albums, Grammys, and charts.', 'keywords': ['music', 'afrobeats', 'burna', 'wizkid', 'davido', 'rihanna', 'album', 'concert', 'singer', 'grammy']},
        {'slug': 'nollywood-film', 'name': 'Nollywood & Film', 'parent': 'entertainment', 'desc': 'Nollywood blockbusters, Hollywood releases, cinema, and streaming.', 'keywords': ['film', 'movie', 'nollywood', 'cinema', 'dune', 'premiere', 'actor', 'actress', 'netflix', 'box office']},
        {'slug': 'celebrity-lifestyle', 'name': 'Celebrity & Media', 'parent': 'entertainment', 'desc': 'Red carpet moments, broadcasting, pop culture, and viral stories.', 'keywords': ['celebrity', 'award', 'festival', 'television', 'viral', 'wedding', 'entertainment', 'pop culture']},
    ],
    'culture': [
        {'slug': 'arts-and-heritage', 'name': 'Arts & Heritage', 'parent': 'culture', 'desc': 'Visual art, museums, cultural preservation, and African heritage.', 'keywords': ['visual art', 'culture', 'heritage', 'museum', 'indigenous', 'festival', 'history', 'tradition', 'church']},
        {'slug': 'film-tv-criticism', 'name': 'Film & Screen', 'parent': 'culture', 'desc': 'Cinema debates, global premieres, television, and storytelling.', 'keywords': ['film', 'dune', 'premiere', 'documentary', 'cinema', 'theatre', 'music', 'screen']},
        {'slug': 'books-and-ideas', 'name': 'Books & Society', 'parent': 'culture', 'desc': 'Literature, faith, philosophy, and how society is changing.', 'keywords': ['book', 'author', 'society', 'church', 'cleric', 'community', 'religion', 'identity']},
    ],
    'earth': [
        {'slug': 'climate-and-weather', 'name': 'Climate & Weather', 'parent': 'earth', 'desc': 'Extreme weather, climate summits, floods, heatwaves, and carbon.', 'keywords': ['climate', 'weather', 'flood', 'storm', 'carbon', 'emissions', 'environment', 'drought', 'rainfall']},
        {'slug': 'sustainability-waste', 'name': 'Sustainability', 'parent': 'earth', 'desc': 'Recycling, urban composting, green cities, and conservation.', 'keywords': ['compost', 'landfill', 'waste', 'recycl', 'sustainable', 'conservation', 'forest', 'ogiek', 'wildlife']},
        {'slug': 'clean-energy', 'name': 'Clean Energy', 'parent': 'earth', 'desc': 'Solar power, power-grid transition, renewables, and electric transit.', 'keywords': ['solar', 'renewable', 'clean energy', 'power grid', 'electric vehicle', 'cng', 'battery']},
    ],
    'security': [
        {'slug': 'defence-military', 'name': 'Defence & Military', 'parent': 'security', 'desc': 'Armed forces, national defence operations, and regional security.', 'keywords': ['military', 'army', 'soldier', 'defence', 'nscdc', 'troops', 'bandit', 'insurgent', 'security forces']},
        {'slug': 'policing-crime', 'name': 'Policing & Crime', 'parent': 'security', 'desc': 'Nigeria Police Force investigations, arrests, and public safety.', 'keywords': ['police', 'arrest', 'suspect', 'crime', 'investigation', 'kidnap', 'abduct', 'sextortion']},
        {'slug': 'anti-corruption-efcc', 'name': 'Anti-Corruption & EFCC', 'parent': 'security', 'desc': 'EFCC, ICPC, financial crimes, and public-sector accountability.', 'keywords': ['efcc', 'icpc', 'fraud', 'corruption', 'money laundering', 'prosecution', 'embezzlement']},
    ],
    'health': [
        {'slug': 'public-health', 'name': 'Public Health', 'parent': 'health', 'desc': 'Disease prevention, vaccines, hospitals, and health policy.', 'keywords': ['health', 'hospital', 'doctor', 'medical', 'vaccine', 'disease', 'patient', 'clinic']},
        {'slug': 'medical-breakthroughs', 'name': 'Medical Research', 'parent': 'health', 'desc': 'Cancer screening, clinical trials, FDA/NAFDAC approvals, and drugs.', 'keywords': ['cancer', 'fda', 'nafdac', 'blood test', 'clinical trial', 'medical research', 'treatment', 'therapy']},
        {'slug': 'wellness-mental-health', 'name': 'Wellness & Care', 'parent': 'health', 'desc': 'Nutrition, mental wellbeing, maternal care, and everyday health.', 'keywords': ['mental health', 'nutrition', 'wellness', 'maternal', 'fitness', 'therapy', 'suicide prevention']},
    ],
    'science': [
        {'slug': 'space-astronomy', 'name': 'Space & Astronomy', 'parent': 'science', 'desc': 'NASA, satellites, spaceflight, and cosmic discoveries.', 'keywords': ['space', 'nasa', 'satellite', 'mars', 'lunar', 'rocket', 'astronomy', 'orbit']},
        {'slug': 'research-discovery', 'name': 'Discovery & Biotech', 'parent': 'science', 'desc': 'Genetics, biodiversity, physics, and scientific innovation.', 'keywords': ['scientist', 'science', 'researcher', 'genetics', 'biodiversity', 'discovery', 'laboratory']},
    ],
    'Educational': [
        {'slug': 'universities-asuu', 'name': 'Universities & ASUU', 'parent': 'Educational', 'desc': 'Nigerian universities, polytechnics, ASUU, and campus policy.', 'keywords': ['university', 'asuu', 'polytechnic', 'yabatech', 'student', 'campus', 'lecturer', 'tetfund']},
        {'slug': 'waec-jamb-exams', 'name': 'WAEC, JAMB & Schools', 'parent': 'Educational', 'desc': 'National exams, curriculum updates, and secondary education.', 'keywords': ['waec', 'jamb', 'neco', 'exam', 'school', 'teacher', 'curriculum', 'education']},
        {'slug': 'scholarships-skills', 'name': 'Scholarships & Skills', 'parent': 'Educational', 'desc': 'International scholarships, digital skills, and youth opportunities.', 'keywords': ['scholarship', 'fellowship', 'grant', 'training', 'digital skills', 'graduate']},
    ],
    'travel': [
        {'slug': 'explore-nigeria', 'name': 'Explore Nigeria', 'parent': 'travel', 'desc': 'Lagos, Abuja, Calabar, aviation, tourism, and local escapes.', 'keywords': ['flight', 'airport', 'aviation', 'tourism', 'hotel', 'travel', 'festival', 'airline']},
        {'slug': 'global-destinations', 'name': 'Global Destinations', 'parent': 'travel', 'desc': 'International travel guides, airlines, visas, and culture.', 'keywords': ['travel', 'airline', 'flight', 'visa', 'destination', 'london', 'dubai', 'tourism']},
    ],
    'opinion': [
        {'slug': 'analysis-and-commentary', 'name': 'Analysis', 'parent': 'opinion', 'desc': 'Deep political, economic, and global commentary.', 'keywords': ['analysis', 'opinion', 'column', 'perspective', 'debate', 'policy', 'outlook'], 'prefer_features': True},
        {'slug': 'africa-perspectives', 'name': 'Africa Voices', 'parent': 'opinion', 'desc': 'Sharp viewpoints shaping Nigeria and the wider continent.', 'keywords': ['democracy', 'economic reform', 'governance', 'africa', 'perspective', 'future'], 'prefer_features': True},
    ],
    'videos': [
        {'slug': 'video-nigeria', 'name': 'Nigeria Video', 'parent': 'videos', 'desc': 'Broadcast video reports from across Nigeria.', 'keywords': ['nigeria', 'lagos', 'abuja', 'tinubu', 'election', 'business'], 'video_only': True},
        {'slug': 'video-world', 'name': 'World Video', 'parent': 'videos', 'desc': 'International video dispatches and breaking footage.', 'keywords': ['trump', 'europe', 'israel', 'ukraine', 'britain', 'united states', 'japan'], 'video_only': True},
        {'slug': 'video-business-tech', 'name': 'Business & Tech Video', 'parent': 'videos', 'desc': 'Market explainers and technology video reports.', 'keywords': ['business', 'market', 'artificial intelligence', 'tech', 'economy', 'health'], 'video_only': True},
    ],
    'blog': [
        {'slug': 'newsroom-explainers', 'name': 'Explainers', 'parent': 'blog', 'desc': 'Clear, plain-English guides to today’s biggest issues.', 'keywords': ['guide', 'explained', 'explainer', 'reflection', 'how to', 'why'], 'prefer_features': True},
        {'slug': 'community-voices', 'name': 'Community', 'parent': 'blog', 'desc': 'Civic initiatives, grassroots stories, and everyday Nigerians.', 'keywords': ['community', 'disability', 'youth', 'church', 'grassroots', 'compost']},
    ],
}

# Normalize lowercase alias for 'education' -> 'Educational'
SECTION_SUBTOPICS['education'] = SECTION_SUBTOPICS['Educational']


# Flat lookup: topic_slug -> topic dict
TOPIC_BY_SLUG: dict[str, dict] = {}
for _parent_slug, _sub_list in SECTION_SUBTOPICS.items():
    for _t in _sub_list:
        TOPIC_BY_SLUG[_t['slug']] = _t


# Curated keywords for sparse newly-added BBC top-level categories so they are NEVER empty!
CATEGORY_FALLBACK_KEYWORDS: dict[str, list[str]] = {
    'africa': ['africa', 'african', 'nigeria', 'kenya', 'uganda', 'ghana', 'south africa', 'chad', 'ecowas', 'sudan', 'congo', 'drc'],
    'culture': ['culture', 'visual art', 'film', 'dune', 'music', 'church', 'heritage', 'book', 'festival', 'theatre', 'indigenous'],
    'earth': ['climate', 'environment', 'compost', 'landfill', 'waste', 'weather', 'flood', 'power grid', 'clean energy', 'forest', 'ogiek'],
    'travel': ['flight', 'airport', 'aviation', 'travel', 'tourism', 'hotel', 'airline', 'visa', 'destination'],
    'opinion': ['analysis', 'opinion', 'debate', 'perspective', 'policy', 'outlook', 'reflection'],
    'blog': ['community', 'explainer', 'guide', 'disability', 'compost', 'initiative', 'reflection'],
    'science': ['science', 'scientist', 'research', 'space', 'nasa', 'cancer', 'climate', 'genetics'],
}


# Featured homepage quick-jump BBC topics strip
HOMEPAGE_EXPLORE_TOPICS: list[dict] = [
    {'slug': 'nigeria-news', 'name': 'Nigeria'},
    {'slug': '2027-elections-inec', 'name': '2027 Elections'},
    {'slug': 'nigerian-economy-cbn', 'name': 'Nigerian Economy'},
    {'slug': 'ai-and-future-tech', 'name': 'AI & Tech'},
    {'slug': 'premier-league', 'name': 'Premier League'},
    {'slug': 'middle-east', 'name': 'Middle East'},
    {'slug': 'afrobeats-music', 'name': 'Afrobeats & Music'},
    {'slug': 'climate-and-weather', 'name': 'Climate & Earth'},
    {'slug': 'cybersecurity', 'name': 'Cybersecurity'},
    {'slug': 'anti-corruption-efcc', 'name': 'EFCC & Justice'},
]


def get_subtopics_for_category(slug: str) -> list[dict]:
    """Return BBC-style sub-topics strictly belonging to `slug` (never repeating top-level categories)."""
    if not slug:
        return []
    return list(SECTION_SUBTOPICS.get(slug) or SECTION_SUBTOPICS.get(slug.lower()) or [])


def get_topic_by_slug(topic_slug: str) -> dict | None:
    return TOPIC_BY_SLUG.get((topic_slug or '').strip().lower())


def _build_topic_query(topic: dict, parent_category=None):
    """Build filtered, ordered SQLAlchemy query for a topic using fast LIMIT checks instead of full COUNT(*)."""
    from sqlalchemy import case
    from sqlalchemy.orm import defer, joinedload
    from app.models.article import Article

    base_q = Article.query.filter(Article.status == 'published')
    if topic.get('video_only'):
        base_q = base_q.filter(
            or_(
                cast(Article.content_blocks, String).ilike('%"type": "video"%'),
                cast(Article.content_blocks, String).ilike('%"type":"video"%'),
            )
        )

    keywords = [kw for kw in (topic.get('keywords') or []) if kw and kw.strip()]
    conds = []
    for kw in keywords:
        like_pat = f'%{kw}%'
        conds.append(Article.title.ilike(like_pat))
        conds.append(Article.subtitle.ilike(like_pat))
        conds.append(Article.searchable_text.ilike(like_pat))

    if topic.get('prefer_features'):
        conds.append(Article.content_type.in_(['feature', 'article', 'opinion']))
    if topic.get('prefer_breaking'):
        conds.append(Article.is_breaking == True)
        conds.append(Article.is_featured == True)

    matched_q = base_q.filter(or_(*conds)) if conds else base_q
    sample_count = len(matched_q.with_entities(Article.id).limit(6).all())

    # If a specific topic is narrow (< 6 exact hits), blend seamlessly with parent category stories
    if sample_count < 6 and parent_category is not None and not topic.get('video_only'):
        matched_q = base_q.filter(
            or_(Article.category_id == parent_category.id, *conds) if conds else (Article.category_id == parent_category.id)
        )
        sample_count = len(matched_q.with_entities(Article.id).limit(1).all())

    if sample_count == 0:
        matched_q = base_q

    # Rank stories in the parent desk first when parent_category is a specialized desk (e.g. Business, Tech, Sports)
    order_cols = []
    if parent_category is not None and (parent_category.slug or '').lower() not in ('news', 'videos'):
        order_cols.append(case((Article.category_id == parent_category.id, 1), else_=0).desc())
    order_cols.extend([Article.published_at.desc(), Article.id.desc()])

    return matched_q.options(
        joinedload(Article.category),
        defer(Article.searchable_text),
        defer(Article.content_blocks),
        defer(Article.ai_bullets),
    ), order_cols


def query_topic_slice(topic: dict, parent_category=None, page: int = 1, per_page: int = 14) -> tuple[list, bool]:
    """
    Zero-COUNT(*) topic page fetcher using LIMIT+1 for seamless infinite scroll.
    Ensures page 1 always opens with a story carrying a real hero photograph whenever available.
    """
    matched_q, order_cols = _build_topic_query(topic, parent_category=parent_category)
    rows = (
        matched_q
        .order_by(*order_cols)
        .limit(per_page + 1)
        .offset((page - 1) * per_page)
        .all()
    )
    has_more = len(rows) > per_page
    articles = rows[:per_page]

    if page == 1 and len(articles) > 1 and not articles[0].featured_image:
        with_img_idx = next((i for i, a in enumerate(articles) if a.featured_image), None)
        if with_img_idx is not None:
            articles.insert(0, articles.pop(with_img_idx))

    return articles, has_more


def query_articles_for_topic(topic: dict, parent_category=None, page: int = 1, per_page: int = 14) -> tuple[list, int]:
    """
    Query published articles for a BBC-style /topic/<slug> front using sharp topic-keyword
    matching + parent-desk relevance weighting, ensuring page 1 always opens with a story
    that carries a real hero photograph whenever available.
    """
    matched_q, order_cols = _build_topic_query(topic, parent_category=parent_category)
    total = matched_q.count()
    articles = (
        matched_q
        .order_by(*order_cols)
        .limit(per_page)
        .offset((page - 1) * per_page)
        .all()
    )

    if page == 1 and len(articles) > 1 and not articles[0].featured_image:
        with_img_idx = next((i for i, a in enumerate(articles) if a.featured_image), None)
        if with_img_idx is not None:
            articles.insert(0, articles.pop(with_img_idx))

    return articles, total
