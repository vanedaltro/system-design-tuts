from typing import Literal

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

app = FastAPI(title="Seats API", version="1.0.0")


class Health(BaseModel):
    status: Literal["ok"]


class Seat(BaseModel):
    seat_id: str
    available: bool


class SeatError(BaseModel):
    error: Literal["seat_not_found"]


@app.get("/healthz", response_model=Health)
def health():
    return Health(status="ok")


@app.get("/v1/seats/{seat_id}", response_model=Seat, responses={404: {"model": SeatError}})
def seat(seat_id: str):
    if seat_id == "12":
        return Seat(seat_id="12", available=True)
    body = SeatError(error="seat_not_found")
    return JSONResponse(body.model_dump(), status_code=404)
