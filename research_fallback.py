"""Real cybersecurity research backups, previously checked against arXiv abstracts.

The abstracts below are short, source-based paraphrases, not invented papers.
They are used only when online metadata sources are unavailable or rate-limited.
"""
from datetime import datetime, timezone

PAPERS = [
  [
    "2411.16751",
    "An investigation into the performances of the Current state-of-the-art Naive Bayes, Non-Bayesian and Deep Learning Based Classifier for Phishing Detection: A Survey",
    "This survey reviews Bayesian, non-Bayesian and deep learning phishing detection methods, including recurrent and convolutional networks. It discusses strengths, limitations and possible research directions without establishing that one approach is universally best.",
    "2024-11-24"
  ],
  [
    "2411.15920",
    "An AutoML-based approach for Network Intrusion Detection",
    "The researchers evaluate an automated machine-learning ensemble for detecting network intrusions. Their abstract describes models based on LightGBM, CatBoost and XGBoost and reports comparisons on the NSL-KDD dataset; results on one dataset do not establish guaranteed real-world accuracy.",
    "2024-11-24"
  ],
  [
    "2408.05244",
    "Zero-day attack and ransomware detection",
    "The study investigates machine-learning approaches to detecting zero-day attacks and ransomware using the UGRansome dataset, and contrasts several classifiers. The authors identify a need for more diverse datasets and future analysis of robust real-time detection.",
    "2024-08-08"
  ],
  [
    "2405.13066",
    "Practical Performance of a Distributed Processing Framework for Machine-Learning-based NIDS",
    "This paper evaluates throughput and latency of five machine-learning classifiers deployed in a distributed processing framework for network intrusion detection. It examines processing performance differences and bottlenecks rather than claiming that detection is perfect.",
    "2024-05-20"
  ],
  [
    "2408.05667",
    "PhishLang: A Lightweight, Client-Side Phishing Detection Framework using MobileBERT for Real-Time, Explainable Threat Mitigation",
    "PhishLang is a lightweight client-side phishing-website detection approach based on MobileBERT. The authors describe a browser extension, local inference and an optional large-language-model explanation of why suspicious websites were flagged.",
    "2024-08-11"
  ],
  [
    "2502.20791",
    "Cyber Defense Reinvented: Large Language Models as Threat Intelligence Copilots",
    "The paper presents CYLENS, a large-language-model copilot for cyber threat intelligence. It supports security analysts across threat contextualization, correlation, detection, prioritization and remediation, and reports evaluations of its threat-analysis capabilities.",
    "2025-02-28"
  ],
  [
    "2509.23573",
    "Uncovering Vulnerabilities of LLM-Assisted Cyber Threat Intelligence",
    "This paper analyzes shortcomings of large language models used in cyber threat intelligence. It discusses spurious correlations, conflicting knowledge and limited generalization in practical security-analysis tasks based on benchmark and threat-report evaluations.",
    "2025-09-28"
  ],
  [
    "2503.23175",
    "Large Language Models are Unreliable for Cyber Threat Intelligence",
    "The researchers evaluate the consistency and confidence of large language models on cyber threat intelligence tasks using hundreds of threat reports. They report important limitations and overconfidence, arguing against blind reliance on AI in real security work.",
    "2025-03-29"
  ],
  [
    "2507.16241",
    "eX-NIDS: A Framework for Explainable Network Intrusion Detection Leveraging Large Language Models",
    "eX-NIDS combines network-flow intrusion alerts with contextual cyber threat intelligence to help language models explain why traffic was marked malicious. The study compares contextualized explanations against a simple prompting baseline.",
    "2025-07-22"
  ],
  [
    "2606.25863",
    "Automated Detection of Configuration-Specific Security Vulnerabilities via Patch Analysis",
    "PatchLens analyzes how source-code security patches relate to different build configurations in C/C++ software, including Linux and FFmpeg. It aims to determine which configurations contained a vulnerability without compiling every possible variant.",
    "2026-06-24"
  ],
  [
    "2408.01667",
    "Automated Phishing Detection Using URLs and Webpages",
    "The study proposes an LLM-agent approach to identify phishing sites using URLs, webpage evidence and information retrieved online, rather than relying only on a fixed static reference list. The authors describe a proof of concept, evaluation and limitations.",
    "2024-08-03"
  ],
  [
    "2509.10858",
    "Large Language Models for Security Operations Centers: A Comprehensive Survey",
    "This survey reviews how large language models may support security operations centers through log analysis, incident triage, detection, threat intelligence and response. It discusses applications and limitations rather than proving that AI can replace analysts.",
    "2025-09-13"
  ]
]


def choose_paper(history: dict, now: datetime | None = None) -> dict:
    used = set(history.get("papers", []))
    today = now or datetime.now(timezone.utc)
    start = today.date().toordinal() % len(PAPERS)
    candidates = PAPERS[start:] + PAPERS[:start]
    for paper_id, title, abstract, published in candidates:
        url = "https://arxiv.org/abs/" + paper_id
        if url in used:
            continue
        return {
            "title": title, "abstract": abstract, "url": url,
            "authors": [], "published": published,
            "metadata_source": "arXiv verified fallback catalog",
            "source_is_curated": True,
        }
    # Never fabricate a source. If a prolonged provider outage exhausted the
    # catalog, an older genuinely sourced paper is preferable to no daily
    # briefing; the caller clearly marks it as reused.
    paper_id, title, abstract, published = candidates[0]
    return {
        "title": title, "abstract": abstract,
        "url": "https://arxiv.org/abs/" + paper_id,
        "authors": [], "published": published,
        "metadata_source": "arXiv verified fallback catalog",
        "source_is_curated": True, "reused_previous_source": True,
    }
