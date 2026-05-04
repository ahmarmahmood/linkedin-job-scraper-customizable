import os

CVS_DIR = os.path.join(os.path.dirname(__file__), 'CVs')

# Keywords derived from actual CV content
CV_PROFILES = {
    # CV1: Power BI Developer | Data Analyst | Business Intelligence Specialist
    # Skills: Power BI, DAX, Power Query, Azure Data Factory, SQL Server, Databricks, Data Warehouse
    'CV1_PowerBI_DataAnalyst_AhmarMahmood.docx': [
        'power bi', 'powerbi', 'dax', 'power query',
        'data analyst', 'bi analyst', 'bi developer', 'bi specialist',
        'business intelligence', 'reporting analyst', 'reporting engineer',
        'data visualization', 'data visualisation', 'dashboard developer',
        'tableau', 'looker', 'qlik', 'ssrs', 'paginated report',
        'kpi', 'analytics developer', 'report developer',
    ],

    # CV2: Senior Data Engineer | Azure Cloud Architect | Databricks & ELT Specialist
    # Skills: ADF, Databricks, Delta Lake, PySpark, Azure, ELT/ETL, Kafka, Dagster
    'CV2_DataEngineer_Azure_AhmarMahmood.docx': [
        'data engineer', 'azure data factory', 'databricks', 'delta lake',
        'etl', 'elt', 'pyspark', 'spark', 'dbt', 'airflow', 'dagster',
        'data pipeline', 'data platform', 'lakehouse', 'data lake',
        'analytics engineer', 'data warehouse engineer',
        'azure synapse', 'synapse', 'microsoft fabric', 'azure fabric',
        'snowflake', 'gcp data', 'aws data', 'nifi', 'apache nifi',
        'kafka', 'data architect', 'data infrastructure',
    ],

    # CV3: AI Solutions Architect | Intelligent Automation Engineer
    # Skills: LLM, OpenAI, Claude, n8n, RPA, NLP, RAG, Python automation
    'CV3_AI_Automation_AhmarMahmood.docx': [
        'ai solutions architect', 'ai automation', 'intelligent automation',
        'llm engineer', 'n8n', 'rpa developer', 'rpa engineer',
        'workflow automation', 'prompt engineering', 'rag', 'ai agent',
        'conversational ai', 'chatbot developer', 'nlp engineer', 'openai',
        'python automation', 'back office automation', 'helpdesk automation',
        'genai', 'generative ai engineer',
    ],

    # CV4: Technical Solutions Architect | Enterprise Cloud & AI Strategy
    # Skills: Enterprise architecture, Azure, AWS, cloud migration, digital transformation
    'CV4_SolutionsArchitect_AhmarMahmood.docx': [
        'solutions architect', 'enterprise architect', 'cloud architect',
        'technical architect', 'it architect', 'infrastructure architect',
        'cloud strategy', 'digital transformation', 'cloud migration',
        'microservices architect', 'system integration architect',
        'aws architect', 'azure architect',
    ],

    # DB Developer: Database Developer | ETL/ELT Engineer | Data Solutions Architect
    # Skills: SQL, T-SQL, PySpark SQL, stored procedures, schema design, Python DB
    'AhmarMahmood_DB_Developer.docx': [
        'database developer', 'sql developer', 'db developer', 't-sql',
        'database engineer', 'sql server developer', 'stored procedure',
        'pl/sql', 'oracle developer', 'postgresql developer',
        'database administrator', 'dba', 'mysql developer',
        'data solutions architect',
    ],
}

DEFAULT_CV = 'CV1_PowerBI_DataAnalyst_AhmarMahmood.docx'

# A job title must match at least one of these to be processed at all
RELEVANT_TITLE_KEYWORDS = [
    'data engineer', 'data analyst', 'power bi', 'powerbi',
    'business intelligence', 'bi developer', 'bi analyst', 'bi specialist',
    'analytics engineer', 'reporting analyst', 'reporting engineer',
    'data visualization', 'data visualisation', 'dashboard',
    'azure data', 'databricks', 'snowflake',
    'etl developer', 'elt developer', 'data pipeline',
    'data platform', 'data warehouse', 'data architect', 'data infrastructure',
    'solutions architect', 'cloud architect', 'technical architect',
    'database developer', 'sql developer', 'pl/sql', 'oracle developer',
    'automation engineer', 'rpa developer', 'intelligent automation',
    'nifi', 'apache nifi', 'gcp data', 'aws data engineer',
    'ai solutions architect',
]

# Titles containing these are definitely not Ahmar's roles
EXCLUDE_TITLE_KEYWORDS = [
    # Wrong domain
    'frontend', 'front-end', 'full stack', 'fullstack', 'full-stack',
    'mobile developer', 'android', 'ios developer', 'react native',
    'qa engineer', 'quality assurance', 'sqa', 'test engineer', 'tester',
    'game developer', 'unity', 'unreal',
    'devops engineer', 'network engineer', 'security engineer', 'soc analyst',
    'marketing', 'sales engineer', 'recruiter', 'hr ',
    'controls and automation',
    'embedded', 'firmware', 'hardware',
    ' pk]', '[pk]', 'pakistan only',
    # Too junior
    'intern', 'internship', 'entry level', 'fresher', 'graduate',
    # Not his field
    'machine learning engineer', 'ml engineer', 'data scientist',
    'research analyst', 'research scientist',
    # Too senior (above Senior band)
    'staff data', 'staff engineer', 'staff analyst',
    'principal data', 'principal engineer', 'principal analyst', 'principal architect',
    'head of data', 'head of analytics', 'head of engineering',
    'director of data', 'director of analytics', 'director of engineering',
    'vp of', 'vp,', 'vice president',
    'chief data', 'chief analytics', 'cdo', 'cto',
    'managing director', 'group manager',
]


def is_relevant_job(title: str) -> bool:
    t = title.lower()
    if any(kw in t for kw in EXCLUDE_TITLE_KEYWORDS):
        return False
    return any(kw in t for kw in RELEVANT_TITLE_KEYWORDS)


def match_cv(job_title: str, job_description: str = '') -> str:
    combined = (job_title + ' ' + job_description).lower()
    scores = {cv: sum(1 for kw in kws if kw in combined) for cv, kws in CV_PROFILES.items()}
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        best = DEFAULT_CV
    return os.path.join(CVS_DIR, best)
