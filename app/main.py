from fastapi import FastAPI

app = FastAPI(title="Encounter Loot Prep")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
