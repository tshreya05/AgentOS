"""A hand-written skill list with aliases, used by the no-AI baseline.

Each skill is a "tool" (a named technology) or a "concept" (a practice that several tools
can show). Patterns are case-insensitive regexes unless wrapped in (?-i:...).

Built from general knowledge of job descriptions, not tuned to the eval labels.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Skill:
    name: str
    kind: str  # "tool" or "concept"
    patterns: tuple[re.Pattern[str], ...]


def _s(name: str, kind: str, *patterns: str) -> Skill:
    return Skill(name, kind, tuple(re.compile(p, re.IGNORECASE) for p in patterns))


T, C = "tool", "concept"

SKILLS: list[Skill] = [
    # languages
    _s("Python", T, r"\bpython\b"),
    _s("SQL", T, r"\bsql\b"),
    _s("Go", T, r"(?-i:\bGo\b)", r"\bgolang\b"),
    _s("Java", T, r"\bjava\b"),
    _s("JavaScript", T, r"\bjavascript\b", r"(?<!\.)\bjs\b"),
    _s("TypeScript", T, r"\btypescript\b"),
    _s("PHP", T, r"\bphp\b"),
    _s("Rust", T, r"\brust\b"),
    _s("R", T, r"(?-i:\bR\b)"),
    _s("Swift", T, r"\bswift\b"),
    _s("Objective-C", T, r"\bobjective-c\b"),
    _s("Kotlin Multiplatform", T, r"\bkotlin multiplatform\b", r"\bkmp\b"),
    # frameworks
    _s("Spring Boot", T, r"\bspring( boot)?\b"),
    _s("Node.js", T, r"\bnode\.?js\b", r"\bexpress\b"),
    _s("Laravel", T, r"\blaravel\b"),
    _s("FastAPI", T, r"\bfastapi\b"),
    _s("Flask", T, r"\bflask\b"),
    _s("Django", T, r"\bdjango\b"),
    _s("React", T, r"\breact\b"),
    _s("Next.js", T, r"\bnext\.?js\b"),
    _s("Vue.js", T, r"\bvue(\.js)?\b"),
    _s("GraphQL", T, r"\bgraphql\b"),
    _s("gRPC", T, r"\bgrpc\b"),
    _s("SwiftUI", T, r"\bswiftui\b"),
    _s("Combine", T, r"(?-i:\bCombine\b)"),
    _s("Swift Concurrency", T, r"\basync/await\b", r"\bswift concurrency\b"),
    _s("Keychain", T, r"\bkeychain\b"),
    # data and ML
    _s("PostgreSQL", T, r"\bpostgres(ql)?\b"),
    _s("MySQL", T, r"\bmysql\b"),
    _s("Redis", T, r"\bredis\b"),
    _s("Snowflake", T, r"\bsnowflake\b"),
    _s("BigQuery", T, r"\bbigquery\b", r"\bbq\b"),
    _s("dbt", T, r"\bdbt\b"),
    _s("Airflow", T, r"\bairflow\b", r"\bcloud composer\b", r"\bcomposer\b"),
    _s("Spark", T, r"\b(py)?spark\b"),
    _s("Kafka", T, r"\bkafka\b"),
    _s("Pulsar", T, r"\bpulsar\b"),
    _s("RabbitMQ", T, r"\brabbitmq\b"),
    _s("Apache Beam", T, r"\bbeam\b", r"\bdataflow\b"),
    _s("Flink", T, r"\bflink\b"),
    _s("PyTorch", T, r"\bpytorch\b"),
    _s("TensorFlow", T, r"\btensorflow\b"),
    _s("scikit-learn", T, r"\bscikit-learn\b", r"\bsklearn\b"),
    _s("Tableau", T, r"\btableau\b"),
    _s("Power BI", T, r"\bpower ?bi\b"),
    _s("Looker", T, r"\blooker\b", r"\blookml\b"),
    _s("Excel", T, r"\bexcel\b"),
    # infrastructure
    _s("AWS", T, r"\baws\b", r"\bamazon web services\b", r"\bec2\b", r"\bs3\b", r"\beks\b",
       r"\brds\b", r"\blambda\b"),
    _s("GCP", T, r"\bgcp\b", r"\bgoogle cloud\b", r"\bgke\b"),
    _s("Kubernetes", T, r"\bkubernetes\b", r"\bk8s\b", r"\beks\b", r"\bgke\b"),
    _s("Docker", T, r"\bdocker\b", r"\bcontaineri[sz]ed\b"),
    _s("Terraform", T, r"\bterraform\b"),
    _s("Helm", T, r"\bhelm\b"),
    _s("GitHub Actions", T, r"\bgithub actions\b"),
    _s("Jenkins", T, r"\bjenkins\b"),
    _s("Argo CD", T, r"\bargo ?cd\b"),
    _s("Istio", T, r"\bistio\b"),
    _s("Linkerd", T, r"\blinkerd\b"),
    # testing
    _s("Playwright", T, r"\bplaywright\b"),
    _s("Selenium", T, r"\bselenium\b"),
    _s("Cypress", T, r"\bcypress\b"),
    _s("Jest", T, r"\bjest\b"),
    _s("k6", T, r"\bk6\b"),
    _s("JMeter", T, r"\bjmeter\b"),
    _s("ISTQB", T, r"\bistqb\b"),
    # design
    _s("Figma", T, r"\bfigma\b"),
    # generative AI and tooling
    _s("LangChain", T, r"\blangchain\b"),
    _s("LangGraph", T, r"\blanggraph\b"),
    _s("LlamaIndex", T, r"\bllama ?index\b"),
    _s("Hugging Face", T, r"\bhugging ?face\b", r"\btransformers library\b"),
    _s("MLflow", T, r"\bmlflow\b"),
    _s("Azure", T, r"\bazure\b"),
    _s("Git", T, r"\bgit\b", r"\bgithub\b", r"\bgitlab\b"),
    # concepts
    _s("REST APIs", C, r"\brest(ful)?\s+(apis?|endpoints|services)\b", r"\brestful\b"),
    _s("Automated testing", C, r"\bautomated test", r"\bunit tests?\b", r"\bcomponent tests?\b",
       r"\btest automation\b", r"\bpytest\b", r"\bjest\b", r"\bxctest\b", r"\bcypress\b",
       r"\bplaywright\b", r"\bselenium\b", r"\bend-to-end (tests?|testing)\b"),
    _s("Unit testing", C, r"\bunit (tests?|testing)\b", r"\bcomponent tests?\b", r"\bpytest\b",
       r"\bjest\b", r"\bxctest\b"),
    _s("End-to-end testing", C, r"\bend-to-end (tests?|testing)\b", r"\be2e\b", r"\bcypress\b", r"\bplaywright\b",
       r"\bselenium\b"),
    _s("API testing", C, r"\bapi testing\b", r"\bpostman\b"),
    _s("Performance testing", C, r"\bperformance testing\b", r"\bload testing\b", r"\bk6\b",
       r"\bjmeter\b"),
    _s("Performance optimisation", C, r"\bperformance optimi[sz]ation\b",
       r"\b(lcp|core web vitals|page speed|load times?)\b"),
    _s("CI/CD", C, r"\bci/cd\b", r"\bci\b", r"\bcontinuous (integration|delivery|deployment)\b",
       r"\bgithub actions\b", r"\bjenkins\b", r"\bargo ?cd\b", r"\bfastlane\b", r"\bcircleci\b"),
    _s("Infrastructure as code", C, r"\binfrastructure as code\b", r"\biac\b", r"\bterraform\b",
       r"\bpulumi\b", r"\bcloudformation\b"),
    _s("Message queues", C, r"\bmessage queues?\b", r"\brabbitmq\b", r"\bkafka\b", r"\bsqs\b",
       r"\bpub/sub\b"),
    _s("Stream processing", C, r"\bstream(ing)? processing\b", r"\bstreaming\b", r"\bkafka\b",
       r"\bbeam\b", r"\bdataflow\b", r"\bflink\b"),
    _s("Event streaming", C, r"\bevent (streaming|pipeline)\b", r"\bkafka\b", r"\bpulsar\b"),
    _s("Distributed systems", C, r"\bdistributed systems?\b", r"\bmicroservices?\b"),
    _s("Microservices", C, r"\bmicroservices?\b"),
    _s("Observability", C, r"\bobservability\b", r"\bprometheus\b", r"\bgrafana\b",
       r"\bopentelemetry\b", r"\bdatadog\b"),
    _s("SLOs", C, r"\bslos?\b", r"\berror budgets?\b"),
    _s("Incident response", C, r"\bincidents?\b", r"\bpostmortems?\b", r"\bon-call\b"),
    _s("Service mesh", C, r"\bservice mesh\b", r"\bistio\b", r"\blinkerd\b"),
    _s("Multi-region", C, r"\bmulti-region\b"),
    _s("Security", C, r"\bowasp\b", r"\boauth2?\b", r"\bsecure coding\b", r"\bapp security\b"),
    _s("BI tools", C, r"\bbi tools?\b", r"\btableau\b", r"\blooker\b", r"\bpower ?bi\b",
       r"\bdata studio\b"),
    _s("Data visualisation", C, r"\bvisuali[sz](e|ed|ation)\b", r"\bdashboards?\b",
       r"\btableau\b", r"\bpower ?bi\b", r"\blooker\b"),
    _s("A/B testing", C, r"\ba/b tests?\b", r"\ba/b testing\b"),
    _s("Experimentation", C, r"\bexperiment(s|ation)?\b", r"\ba/b tests?\b"),
    _s("Causal inference", C, r"\bcausal inference\b"),
    _s("Data modelling", C, r"\bdata model(l)?ing\b", r"\bdbt\b"),
    _s("Statistics", C, r"\bstatistics\b", r"\bregression\b", r"\bhypothesis test"),
    _s("Marketing attribution", C, r"\battribution\b"),
    _s("Recommender systems", C, r"\brecommend(er|ation)s?\b"),
    _s("LLMs", C, r"\bllms?\b", r"\blanguage models?\b"),
    _s("RAG", C, r"\brag\b", r"\bretrieval-augmented\b"),
    _s("Fine-tuning", C, r"\bfine-tun(e|ed|ing)\b", r"\blora\b"),
    _s("Embeddings", C, r"\bembeddings?\b"),
    _s("Vector databases", C, r"\bvector databases?\b", r"\bpgvector\b", r"\bpinecone\b",
       r"\bweaviate\b", r"\bfaiss\b"),
    _s("ML evaluation", C, r"\bevaluation (frameworks?|harness(es)?)\b"),
    _s("Model deployment", C, r"\bdeploy(ed|ing)? models?\b", r"\bserved models\b",
       r"\bmodel serving\b"),
    _s("MLOps", C, r"\bmlops\b", r"\bmlflow\b", r"\bdeploy(ed|ing)? models?\b", r"\bdrift\b"),
    _s("Search and ranking", C, r"\blearning-to-rank\b", r"\branking\b", r"\bsearch engine\b"),
    _s("Published research", C, r"\bpublications?\b", r"\bpublished\b"),
    _s("Mentoring", C, r"\bmentor(ed|ing|s)?\b"),
    _s("Hiring", C, r"\bhir(ed|ing)\b", r"\brecruit"),
    _s("People management", C, r"\bpeople management\b", r"\bmanag(e|ed|ing) \d+ (engineers|teams)\b",
       r"\bmanaging teams\b"),
    _s("Managing managers", C, r"\bmanag(e|ed|ing) managers\b", r"\bmanager of managers\b"),
    _s("Budgets", C, r"\bbudgets?\b"),
    _s("Headcount planning", C, r"\bheadcount\b"),
    _s("Cross-functional leadership", C, r"\bcross-functional\b"),
    _s("Accessibility", C, r"\baccessibility\b", r"\bwcag\b", r"\bvoiceover\b",
       r"\bdynamic type\b", r"\ba11y\b"),
    _s("Design systems", C, r"\bdesign systems?\b"),
    _s("Usability testing", C, r"\busability (tests?|testing)\b"),
    _s("User research", C, r"\buser research\b", r"\b(customer )?(discovery )?interviews\b",
       r"\busability (tests?|testing)\b"),
    _s("Prototyping", C, r"\bprototyp(e|es|ing)\b", r"\bwireframes?\b"),
    _s("Pricing and packaging", C, r"\bpricing\b", r"\bpackaging\b"),
    _s("Usage-based billing", C, r"\busage-based billing\b", r"\bmetered billing\b"),
    _s("Fintech", C, r"\bfintech\b", r"\bpayments?\b", r"\bbanking\b"),
    _s("Healthcare", C, r"\bhealthcare\b", r"\bhipaa\b"),
    _s("Insurance", C, r"\binsurance\b"),
    _s("HTML and CSS", C, r"\bhtml\b", r"\bcss\b"),
    _s("Agent frameworks", C, r"\bagent(ic)? (frameworks?|workflows?|systems?)\b",
       r"\blangchain\b", r"\blanggraph\b", r"\bllama ?index\b", r"\bcrewai\b",
       r"\bautogen\b", r"\bmulti-agent\b"),
    _s("Prompt engineering", C, r"\bprompt (engineering|design|templates?|tuning)\b"),
    _s("NLP", C, r"\bnlp\b", r"\bnatural language processing\b", r"\btokeni[sz](ation|er)\b",
       r"\btransformers?\b"),
    _s("Machine learning", C, r"\bmachine learning\b", r"\bscikit-learn\b", r"\bsklearn\b",
       r"\bxgboost\b", r"\bregression\b", r"\bclassification\b"),
    _s("Cloud platforms", C, r"\baws\b", r"\bazure\b", r"\bgcp\b", r"\bgoogle cloud\b"),
    _s("Certifications", C, r"\bcertifi(ed|cate|cation)\b"),
    _s("Manufacturing", C, r"\bmanufactur(ing|er)\b", r"\bautomotive\b", r"\bplant\b"),
]

# If a skill is not found, finding one of these counts as weaker ("partial") evidence.
RELATED: dict[str, tuple[str, ...]] = {
    "PostgreSQL": ("MySQL",),
    "MySQL": ("PostgreSQL",),
    "PyTorch": ("TensorFlow",),
    "TensorFlow": ("PyTorch",),
    "Playwright": ("Cypress", "Selenium"),
    "Selenium": ("Cypress", "Playwright"),
    "Cypress": ("Playwright", "Selenium"),
    "Kubernetes": ("Docker",),
    "Power BI": ("Tableau", "Looker"),
    "Looker": ("Tableau", "Power BI"),
    "Tableau": ("Power BI", "Looker"),
    "Spring Boot": ("Java",),
    "Next.js": ("React",),
}

BY_NAME = {s.name: s for s in SKILLS}


def skills_in(text: str) -> list[Skill]:
    """Every skill mentioned in the text, in list order."""
    return [s for s in SKILLS if any(p.search(text) for p in s.patterns)]


def mentions(skill: Skill, text: str) -> bool:
    return any(p.search(text) for p in skill.patterns)
