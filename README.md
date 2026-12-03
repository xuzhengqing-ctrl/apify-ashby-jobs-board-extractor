Ashby Jobs Board and Salary Intelligence Extractor

Extract structured live job postings and disclosed salary bands directly from official company Ashby ATS public job board APIs (used by leading AI and SaaS companies including OpenAI, Ramp, Notion, Linear, and thousands of high-growth startups). Captures job titles, departments, teams, primary and secondary locations, accurate workplace types (Remote vs. Hybrid vs. OnSite), employment types, disclosed salary min/max ranges with currency and interval normalization, equity/commission flags, plain-text descriptions, and direct apply links. Built for recruiting agencies, B2B sales intelligence teams tracking hiring velocity, compensation benchmarks, and job aggregators.

Key Features

1. Multi-Company Batch Extraction: Pass a list of Ashby company board slugs (such as ramp, notion, linear, openai, ashby) or full jobs.ashbyhq.com URLs and extract all active openings concurrently.
2. Accurate Disclosed Salary Parsing: Queries Ashby with includeCompensation=true and parses structured Salary components (salaryMin, salaryMax, salaryCurrency, salaryInterval) alongside normalized annualized figures so monthly or hourly bands are never misread as annual pay.
3. True Remote vs. Hybrid Distinction: Separates fully Remote postings from Hybrid and OnSite roles using Ashby workplaceType rather than relying only on the broader isRemote flag.
4. Precision Recruiting & Sales Filters: Filter by keyword, department/team, city or country location, workplace type, employment type, postedWithinDays recency window, disclosed salary availability, and minimum salary threshold.
5. Fast, Proxy-Free, and Zero API Keys: Reads Ashby official public JSON endpoints directly with zero browser overhead and minimal compute cost.

Common Use Cases

1. B2B Sales & Hiring Velocity Signals: Monitor target accounts on Ashby on a recurring schedule to spot rapid engineering, security, or sales team expansion and new office locations.
2. Executive Search & Recruiting Intelligence: Export open roles filtered by department, remote status, and disclosed salary bands complete with direct apply URLs.
3. Tech Compensation Benchmarking: Aggregate publicly disclosed salary ranges across modern AI and fintech employers by role, department, and currency.

Output Fields

Each exported record includes: jobId, companyBoard, companyTotalOpenRoles, title, department, team, location, secondaryLocations, allLocations, city, region, country, workplaceType, isRemoteOrHybrid, isFullyRemote, employmentType, isListed, publishedAt, publishedDate, hasDisclosedSalary, compensationSummary, salaryMin, salaryMax, salaryCurrency, salaryInterval, annualizedSalaryMin, annualizedSalaryMax, hasEquityComponent, hasCommissionComponent, compensationTierCount, descriptionPreview, descriptionPlain, jobUrl, applyUrl, boardUrl.
