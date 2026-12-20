from fastapi import FastAPI

from backend.api import calendar, day, groups, qa, rooms, search

app = FastAPI(title="Сервис просмотра расписания института", version="1.0.0")

app.include_router(day.router)
app.include_router(groups.router)
app.include_router(search.router)
app.include_router(rooms.router)
app.include_router(qa.router)
app.include_router(calendar.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}