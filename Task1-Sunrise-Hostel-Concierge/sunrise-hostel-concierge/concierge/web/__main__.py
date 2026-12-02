"""Run the web app: python -m concierge.web"""

import uvicorn

from concierge import config, logs

if __name__ == "__main__":
    logs.setup("web")
    s = config.settings()
    uvicorn.run("concierge.web.app:app", host=s["host"], port=int(s["web_port"]), log_config=None)
