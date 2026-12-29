from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Instrument

router = APIRouter(prefix="/api/instruments", tags=["instruments"])


@router.get("")
def list_instruments(db: Session = Depends(get_db)):
    instruments = db.query(Instrument).order_by(Instrument.id.asc()).all()
    return [
        {
            "id": i.id,
            "name": i.name,
            "model": i.model,
            "serial_number": i.serial_number,
            "location": i.location,
            "last_passed_calibration_date": i.last_passed_calibration_date,
        }
        for i in instruments
    ]
