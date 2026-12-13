"""Data Analyzer service (report Figure 1): results. Requirements R03, R04, R08.

Reads results from the Survey DB (aggregates kept by the worker), computes
NPS and CSAT with the standard formulas, and serves them to the admin app at
/api/v1/results through the gateway. It also runs the Segment builder and saves
the status of "Contact me" requests. Identified answers and "Contact me"
requests reach the Liana connector through the worker, not this service.

Endpoints come with backlog cards #22, #15 and #50.
"""

from fastapi import FastAPI

from liana_survey_shared.web.health import health_router

from .insights.routes import router as insights_router
from .routes import router
from .segments.routes import router as segments_router

app = FastAPI(title="LianaSurvey Data Analyzer", version="0.1.0")

app.include_router(health_router(needs_database=True))
app.include_router(router)
app.include_router(insights_router)
app.include_router(segments_router)
