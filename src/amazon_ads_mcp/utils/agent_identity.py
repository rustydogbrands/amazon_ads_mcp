"""Agent identification for Amazon's Agent Policy.

Amazon Business Solutions Agreement, effective 2026-03-04 (Seller Central
help GS83KH2MA7HM69PH): every HTTP/HTTPS request from an agent must carry
"Agent/[agent name]" in its user agent string. Rusty Dog Brands fork change.
"""

AGENT_USER_AGENT = "Agent/RDB-Claude-AmazonAds"
AGENT_HEADERS = {"User-Agent": AGENT_USER_AGENT}
