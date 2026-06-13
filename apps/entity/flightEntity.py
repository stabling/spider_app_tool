from typing import Dict, List

class SegmentEntity:
    def __init__(self,arrivalCityName:str,arrivalAirportName:str,arrivalAirportCode:str,transferDurationHour:int,transferDurationMinute:int):
        self.arrivalCityName = arrivalCityName
        self.arrivalAirportName = arrivalAirportName
        self.arrivalAirportCode = arrivalAirportCode
        self.transferDurationHour = transferDurationHour
        self.transferDurationMinute = transferDurationMinute


class FlightEntity:
    def __init__(self, flightNumbers:str,airlineName:str,transferCount:int,duration:int,minPrice:int,currency:str):
        self.flightNumbers = flightNumbers
        self.airlineName = airlineName
        self.transferCount = transferCount
        self.duration = duration
        if duration != 0:
            duration_hour = int(duration / 60)
            duration_minute = int(duration % 60)
        else:
            duration_hour = 0
            duration_minute = 0
        self.durationHour = duration_hour
        self.durationMinute = duration_minute
        self.minPrice = int(minPrice)
        self.currency = currency
        self.weightedScore = None
        self.top_city = None
        self._items : Dict[str, SegmentEntity] = {}

    def set_weighted_score(self, weighted_score: float):
        self.weightedScore = weighted_score

    def set_top_city(self, top_city: str):
        self.top_city = top_city

    def get_top_city(self):
        return self.top_city

    def get_weighted_score(self):
        if self.weightedScore is None:
            return 0.0
        else:
            return self.weightedScore
    def add_segment(self,  segment: SegmentEntity):
        self._items[segment.arrivalAirportCode] = segment

    def get_segments(self) -> List[SegmentEntity]:
        """获取所有商品列表"""
        return list(self._items.values())
