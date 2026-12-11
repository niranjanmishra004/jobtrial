"""Skill dictionary: canonical name -> extra aliases (all matched case-insensitively)."""
import re

SKILLS: dict[str, list[str]] = {
    # languages
    "Python": ["python3"], "Java": [], "JavaScript": ["ecmascript", "es6"], "TypeScript": [],
    "Golang": ["go lang"], "Rust": [], "C++": [], "C#": [], "PHP": [], "Ruby": [], "Kotlin": [],
    "Swift": [], "Scala": [], "Bash": ["shell scripting", "shell script", "bash scripting", "shell"],
    "PowerShell": [], "SQL": [], "Perl": [],
    # data stores / messaging
    "PostgreSQL": ["postgres"], "MySQL": [], "MongoDB": ["mongo"], "Redis": [],
    "Elasticsearch": ["elastic search"], "Kafka": ["apache kafka"], "RabbitMQ": [],
    # web
    "React": ["reactjs", "react.js"], "Angular": ["angularjs"], "Vue.js": ["vuejs", "vue"],
    "Next.js": ["nextjs"], "Node.js": ["nodejs", "node"], "Express.js": ["expressjs", "express"],
    "Django": [], "Flask": [], "FastAPI": [], "Spring Boot": ["springboot", "spring"],
    ".NET": ["dotnet", "asp.net", ".net core"], "HTML": ["html5"], "CSS": ["css3"],
    "Tailwind CSS": ["tailwind"], "REST API": ["rest apis", "restful", "rest"], "GraphQL": [],
    # devops / cloud
    "Docker": [], "Kubernetes": ["k8s"], "Helm": [], "Terraform": [], "Ansible": [],
    "Puppet": [], "Chef": [], "Jenkins": [], "GitHub Actions": ["gh actions"],
    "GitLab CI": ["gitlab-ci", "gitlab ci/cd"], "ArgoCD": ["argo cd"], "CI/CD": ["cicd", "ci cd"],
    "AWS": ["amazon web services"], "Azure": ["microsoft azure"], "GCP": ["google cloud", "google cloud platform"],
    "EC2": [], "S3": [], "Lambda": ["aws lambda"], "CloudFormation": [], "OpenShift": [],
    "Vagrant": [], "Packer": [], "Vault": ["hashicorp vault"], "Istio": [], "Serverless": [],
    # linux / sysadmin
    "Linux": ["gnu/linux"], "Ubuntu": [], "RHEL": ["red hat", "redhat", "centos"],
    "Nginx": [], "Apache": ["httpd"], "Windows Server": [], "Active Directory": ["ad ds"],
    "Microsoft 365": ["office 365", "o365"], "VMware": ["vsphere", "esxi"],
    "Virtualization": ["virtualisation"], "Networking": ["computer networks", "network administration"],
    "TCP/IP": ["tcp ip"], "DNS": [], "Load Balancing": ["load balancer", "haproxy"], "VPN": [],
    "Firewall": ["iptables", "nftables"], "IAM": [], "SIEM": [],
    # observability
    "Prometheus": [], "Grafana": [], "ELK": ["elk stack"], "Datadog": [], "Splunk": [],
    "Nagios": [], "Zabbix": [], "Monitoring": [], "Observability": [], "SRE": ["site reliability"],
    # tools / practices
    "Git": [], "GitHub": [], "GitLab": [], "Bitbucket": [], "Jira": [], "Agile": [], "Scrum": [],
    "Microservices": ["micro services"], "System Design": [], "Troubleshooting": ["trouble shooting"],
    "Automation": [], "DevOps": [], "Cloud Computing": [],
    # data / ml
    "Pandas": [], "NumPy": [], "Machine Learning": ["ml"], "TensorFlow": [], "PyTorch": [],
    "Data Analysis": ["data analytics"], "Power BI": ["powerbi"], "Tableau": [],
    "Excel": ["ms excel", "microsoft excel"],
    # testing / design
    "Selenium": [], "Pytest": [], "JUnit": [], "Postman": [], "Figma": [],
    # design / creative
    "Adobe Photoshop": ["photoshop"], "Adobe Illustrator": ["illustrator"],
    "Adobe XD": ["adobe xd"], "Sketch": [], "Canva": [],
    "Design Systems": ["design system"], "UI/UX Design": ["ui ux", "ux ui", "user experience design", "user interface design"],
    "Graphic Design": ["graphic designer"], "Visual Design": ["visual designer"],
    "Prototyping": ["prototyping", "prototype"], "Wireframing": ["wireframing", "wireframe"],
    "User Research": ["ux research"], "Brand Identity": ["brand identities", "branding"],
    # backend / php
    "Laravel": ["laravel framework"], "Symfony": [], "Composer": ["php composer"],
    "Eloquent": ["eloquent orm"], "Blade": ["blade templates"], "PHPUnit": [],
    "WordPress": [],
}


def _pattern(aliases: set[str]) -> re.Pattern:
    alts = sorted((re.escape(a).replace(r"\ ", r"\s+") for a in aliases), key=len, reverse=True)
    return re.compile(r"(?<![A-Za-z0-9+#])(?:" + "|".join(alts) + r")(?![A-Za-z0-9+#])", re.I)


ALIASES: dict[str, set[str]] = {k: {k.lower(), *[a.lower() for a in v]} for k, v in SKILLS.items()}
SKILL_PATTERNS: list[tuple[str, re.Pattern]] = [(k, _pattern(v)) for k, v in ALIASES.items()]
_LOWER_TO_CANON = {k.lower(): k for k in SKILLS}


def aliases_for(skill: str) -> set[str]:
    """Aliases for a skill name the user may have typed (unknown skills match themselves)."""
    canon = _LOWER_TO_CANON.get(skill.strip().lower())
    return ALIASES[canon] if canon else {skill.strip().lower()}


ROLE_SKILLS: dict[str, set[str]] = {
    "DevOps Engineer": {"Docker", "Kubernetes", "Terraform", "Ansible", "Jenkins", "CI/CD", "AWS", "Linux", "GitHub Actions", "Prometheus", "Grafana"},
    "Site Reliability Engineer": {"Kubernetes", "Prometheus", "Grafana", "Linux", "Python", "Terraform", "Monitoring", "Observability", "SRE"},
    "System Administrator": {"Linux", "Windows Server", "Active Directory", "Bash", "Networking", "VMware", "Nginx", "Apache", "Troubleshooting", "Virtualization"},
    "Linux Administrator": {"Linux", "Bash", "Nginx", "Apache", "Ansible", "Networking", "RHEL", "Ubuntu"},
    "Cloud Engineer": {"AWS", "Azure", "GCP", "Terraform", "Kubernetes", "Docker", "Cloud Computing"},
    "Platform Engineer": {"Kubernetes", "Terraform", "Helm", "ArgoCD", "Docker", "Golang"},
    "Network Engineer": {"Networking", "TCP/IP", "DNS", "Firewall", "VPN", "Load Balancing"},
    "Backend Developer": {"Python", "Django", "Flask", "FastAPI", "Node.js", "Java", "Spring Boot", "PostgreSQL", "MySQL", "REST API"},
    "PHP Developer": {"PHP", "Laravel", "Symfony", "Composer", "Eloquent", "Blade", "PHPUnit", "MySQL", "PostgreSQL", "Redis", "REST API", "Elasticsearch", "Nginx", "Docker", "GitHub Actions", "CI/CD"},
    "Frontend Developer": {"React", "JavaScript", "TypeScript", "HTML", "CSS", "Angular", "Vue.js", "Next.js"},
    "Full Stack Developer": {"React", "Node.js", "Python", "Django", "JavaScript", "PostgreSQL", "MongoDB"},
    "Data Analyst": {"SQL", "Excel", "Power BI", "Tableau", "Python", "Pandas"},
    "Machine Learning Engineer": {"Python", "Machine Learning", "TensorFlow", "PyTorch", "Pandas", "NumPy"},
    "QA Engineer": {"Selenium", "Pytest", "JUnit", "Postman", "Agile"},
    "Graphic Designer": {"Figma", "Adobe Photoshop", "Adobe Illustrator", "Adobe XD", "Sketch", "Canva", "Graphic Design", "Visual Design", "Brand Identity"},
    "UI/UX Designer": {"Figma", "Adobe XD", "Sketch", "Design Systems", "Prototyping", "Wireframing", "User Research", "UI/UX Design"},
    "Product Designer": {"Figma", "Design Systems", "Prototyping", "User Research", "Wireframing", "UI/UX Design"},
    "Visual Designer": {"Figma", "Visual Design", "Graphic Design", "Adobe Illustrator", "Adobe Photoshop", "Brand Identity"},
    "Web Designer": {"Figma", "HTML", "CSS", "Adobe Photoshop", "Design Systems", "Wireframing"},
}


ROLE_GENERIC_WORDS = {"engineer", "developer", "designer", "administrator", "manager", "analyst", "specialist"}


def suggest_roles_for_skills(skills: list[str], limit: int = 8, text: str = "") -> list[str]:
    """Rank exact job titles from skills and words in the user's own CV text."""
    have = {s.strip().lower() for s in skills if isinstance(s, str)}
    low = (text or "").lower()
    scored = []
    for role, needed in ROLE_SKILLS.items():
        score = len({s.lower() for s in needed} & have)
        if role.lower() in low:
            score += 3
        distinct = [w for w in re.findall(r"[a-z]+", role.lower())
                    if len(w) > 2 and w not in ROLE_GENERIC_WORDS]
        if distinct and any(w in low for w in distinct):
            score += 2
        if score:
            scored.append((score, role))
    return [role for _, role in sorted(scored, key=lambda x: (-x[0], x[1]))[:limit]]

