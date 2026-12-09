"""Trip history: from the published monthly files to the demand table.

catalog      list of monthly files on the open-data page
download     polite, cached downloads with a provenance record
ecobici_csv  read one Ecobici file into clean trips (system-specific: the quirks live here)
demand       departures and arrivals per station and interval (generic: the data contract)
"""
