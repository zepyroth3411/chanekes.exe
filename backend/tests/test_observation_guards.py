from datetime import datetime, timezone, timedelta
import pytest
from app.schemas.observations import EventObservation
from uuid import uuid4

def test_invalid_observation():
    now = datetime.now(timezone.utc)
    values = dict(event_id=uuid4(), source_type="camera", source_reference="demo",
                  summary="Reporte", observed_at=now, received_at=now)
    for extra in ({"data_mode":"observed"}, {"verification_status":"corroborated"},
                  {"received_at":now.replace(tzinfo=None)},
                  {"observed_at":now+timedelta(seconds=1)}):
        with pytest.raises(ValueError):
            EventObservation(**{**values, **extra})
