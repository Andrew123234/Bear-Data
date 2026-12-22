"""Generate a PDF dictionary for the enriched master tables."""
from pathlib import Path
import csv
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'output/pdf/tempe_data_dictionary.pdf'

common = {
'GEOID':'12-digit Census block-group identifier; keep as text to retain its leading zero.',
'NAMELSAD':'Block group label; not unique without GEOID.',
'acs_population':'Estimated total residents in the block group (ACS B01003_001E).',
'acs_median_household_income':'Estimated median household income in 2024 inflation-adjusted dollars (B19013_001E).',
'acs_households':'Estimated occupied housing units in the block group (B25044_001E).',
'acs_zero_vehicle_households':'Estimated owner- and renter-occupied households with no vehicle available (B25044_003E + B25044_010E).',
'acs_workers_16_plus':'Estimated workers age 16 or older in the commuting universe (B08301_001E).',
'acs_transit_commuters':'Estimated workers commuting by public transportation, excluding taxicab (B08301_010E).',
'acs_zero_vehicle_household_pct':'100 times zero-vehicle households divided by all households; percentage points.',
'acs_transit_commuter_pct':'100 times transit commuters divided by workers age 16 or older; percentage points.',
'in_tempe_boundary':'True when the feature meets the project city-boundary spatial test; see notebook for geometry method.',
}
stop = {
'stop_id':'GTFS identifier for the Tempe stop; retain as text.', 'stop_code':'Public-facing stop code, where available.',
'stop_name':'Stop name.', 'stop_desc':'Stop description, often including travel direction and intersection placement.',
'stop_lat':'Stop latitude in decimal degrees.', 'stop_lon':'Stop longitude in decimal degrees.',
'travel_dir':'Direction parsed from stop description (NB, SB, EB, WB, or other).',
'intersection_position':'Position parsed from description: FS far side, NS near side, AT at location, MB mid-block, or unspecified.',
'flag_zone':'True if description identifies a hail-anywhere flag zone.',
'equipment':'Original equipment field; populated values do not identify usable amenity information.',
'weekday_trips':'Scheduled stop-level departures on representative weekday November 4, 2026.',
'saturday_trips':'Scheduled stop-level departures on representative Saturday November 7, 2026.',
'weekday_peak_trips':'Weekday departures during 7-9 AM and 4-6 PM.',
'weekday_am_peak_trips':'Weekday departures during 7-9 AM.', 'weekday_pm_peak_trips':'Weekday departures during 4-6 PM.',
'routes':'Route identifiers serving the stop, joined into text.', 'n_routes':'Number of routes serving the stop.',
'has_rail':'True if a rail route serves the stop.', 'n_routes_weekday':'Number of routes with service on the representative weekday.',
'weekday_boardings_recent':'Recent weekday boardings measure aggregated from the ridership data; units assumed average daily boardings.',
'weekend_boardings_recent':'Recent weekend boardings measure aggregated from the ridership data; units assumed average daily boardings.',
'weekday_boardings_2018':'Weekday boardings measure from 2018; units assumed average daily boardings.',
'weekend_boardings_2018':'Weekend boardings measure from 2018; units assumed average daily boardings.',
'weekday_boardings_q2024_1':'Weekday boardings measure for 2024 Q1; units assumed average daily boardings.',
'weekend_boardings_q2024_1':'Weekend boardings measure for 2024 Q1; units assumed average daily boardings.',
'area_id':'GTFS area identifier(s) associated with the stop, if any.', 'area_name':'GTFS area name(s), if any.',
'seg_xd_segment_id':'Identifier of the nearest MAG road segment.', 'seg_road_name':'Name of nearest MAG road segment.',
'seg_functional_classification':'Road classification of the nearest MAG segment.',
'seg_daily_delay':'Daily delay measure for nearest MAG segment; source units undocumented.',
'seg_peak_tti':'Peak travel-time index of nearest segment: peak travel time divided by free-flow time.',
'seg_peak_pti':'Peak planning-time index of nearest segment: 95th-percentile travel time divided by free-flow time.',
'seg_peak_lottr':'Peak level of travel-time reliability of nearest segment.',
'seg_average_speed':'Average speed of nearest segment, miles per hour.', 'seg_free_flow_speed':'Free-flow speed of nearest segment, miles per hour.',
'nearest_seg_m':'Distance to nearest MAG segment in meters.',
'weekday_boardings_per_trip':'Recent weekday boardings divided by scheduled weekday trips; dates differ, so indicative only.',
'ridership_recovery_vs_2018':'Recent weekday boardings divided by 2018 weekday boardings; ratio.',
}
segment = {
'xd_segment_id':'MAG XD road-segment identifier; retain as text.', 'road_name':'Name of the road.',
'route_id':'MAG route or corridor label; not necessarily a GTFS route identifier.',
'functional_classification':'Road functional class, such as principal arterial.', 'functional_classification_code':'Numeric code for the road functional classification.',
'daily_delay':'Daily delay measure for segment; source units undocumented.',
'peak_tti':'Peak travel-time index: peak travel time divided by free-flow travel time.',
'peak_pti':'Peak planning-time index: 95th-percentile travel time divided by free-flow travel time.',
'peak_lottr':'Peak level of travel-time reliability measure.',
'average_speed':'Average speed in miles per hour.', 'free_flow_speed':'Free-flow speed in miles per hour.',
'miles':'Segment length as reported in MAG data, in miles.', 'n_pieces':'Number of source geometry pieces dissolved into this segment.',
'SHAPE__Length':'Sum of source geometry-piece length field; source units not documented.',
'speed_ratio':'Average speed divided by free-flow speed.', 'street_key':'Normalized road name used for the street-name traffic-count join.',
'nearest_stop_id':'Identifier of nearest Tempe stop.', 'nearest_stop_m':'Distance to nearest Tempe stop, meters.',
'stops_within_400m':'Number of Tempe stops within 400 meters of the segment.',
'weekday_trips_within_400m':'Sum of scheduled weekday trips at Tempe stops within 400 meters.',
'weekday_peak_trips_within_400m':'Sum of scheduled weekday peak trips at Tempe stops within 400 meters.',
'routes_within_400m':'Number of distinct routes serving Tempe stops within 400 meters.',
'nearest_any_stop_m':'Distance to nearest Valley Metro stop in any jurisdiction, meters.',
'nearest_any_stop_juris':'Jurisdiction of the nearest Valley Metro stop.',
'any_stops_within_400m':'Number of Valley Metro stops in any jurisdiction within 400 meters.',
'weekday_boardings_within_400m':'Sum of available recent weekday boardings at Tempe stops within 400 meters; missing if no observed values.',
'road_count_median_24h':'Median 24-hour vehicle count among records matched by normalized road name.',
'road_count_max_24h':'Maximum 24-hour vehicle count among records matched by normalized road name.',
'road_n_counts':'Number of traffic-count records matched to the road name.',
'road_count_latest':'Latest date among traffic-count records matched by road name.',
'top_quartile_delay':'True if daily delay is at or above the 75th percentile across segments.',
'poor_transit_access':'True if nearest Tempe stop is more than 400 meters away.',
'flag_congested_poor_access':'True if top-quartile delay and poor Tempe-stop access are both present.',
'is_surface_street':'True when the segment is classified as a surface street rather than a freeway or interstate.',
'flag_surface_congested_poor_access':'True if the segment is a surface street with top-quartile delay and poor Tempe-stop access.',
'poor_access_any_stop':'True if nearest Valley Metro stop of any jurisdiction is more than 400 meters away.',
'flag_priority_in_tempe':'True if segment meets surface-street, delay, Tempe boundary, and poor-access criteria, including any-city stops.',
'geometry_wkt':'Road geometry in well-known text (WKT), longitude/latitude coordinates.',
}

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name='DictionaryTitle', parent=styles['Title'], fontSize=20, leading=24, textColor=colors.HexColor('#17345a'), spaceAfter=12))
styles.add(ParagraphStyle(name='SmallCell', parent=styles['BodyText'], fontSize=8.4, leading=11))
styles.add(ParagraphStyle(name='FieldCell', parent=styles['BodyText'], fontName='Courier', fontSize=7.4, leading=10, wordWrap='CJK'))
styles.add(ParagraphStyle(name='FooterNote', parent=styles['BodyText'], alignment=TA_CENTER, fontSize=8, textColor=colors.grey))
story = [Paragraph('Tempe transit data dictionary', styles['DictionaryTitle']),
 Paragraph('A guide to every variable in the two demographic-enriched master datasets.', styles['BodyText']), Spacer(1, 10),
 Paragraph('<b>How to read these files.</b> The stop file has one row per stop; the segment file has one row per road segment. Both retain transportation fields and add Census block-group context. Blank values mean unavailable, not zero.', styles['BodyText']), Spacer(1, 8),
 Paragraph('<b>Interpretation.</b> ACS 2020-2024 five-year values are survey estimates for entire block groups, not individual riders. Multiple rows can share a GEOID; do not sum repeated block-group population across stops or segments. Stops use point-in-polygon matching; segments use a representative point. Three segments did not match.', styles['BodyText']), Spacer(1, 8),
 Paragraph('<b>Data limitations.</b> Ridership units are undocumented and assumed average daily boardings. Recent ridership and the 2026 schedule cover different periods. Traffic counts are matched by road name, not location. ACS special missing/suppressed numeric codes may remain in the source-derived fields: validate values before analysis. ACS margins of error are not included.', styles['BodyText']), Spacer(1, 12)]

def add_section(title, filename, mapping):
    with (ROOT / 'outputs' / filename).open(newline='') as f:
        fields = next(csv.reader(f))
    missing = set(fields) - set(mapping) - set(common)
    if missing:
        raise ValueError(f'Undocumented columns in {filename}: {missing}')
    story.append(Paragraph(title, styles['Heading1']))
    story.append(Paragraph(escape(filename) + f' - {len(fields)} columns', styles['BodyText']))
    story.append(Spacer(1, 6))
    rows = [[Paragraph('<b>Variable</b>', styles['SmallCell']), Paragraph('<b>Meaning</b>', styles['SmallCell'])]]
    for field in fields:
        rows.append([Paragraph(escape(field), styles['FieldCell']), Paragraph(escape(mapping.get(field, common.get(field, ''))), styles['SmallCell'])])
    table = Table(rows, colWidths=[175, 340], repeatRows=1, hAlign='LEFT')
    table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#dce8f5')),('VALIGN',(0,0),(-1,-1),'TOP'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f4f7fa')]),('BOTTOMPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),5),('LINEBELOW',(0,0),(-1,0),0.5,colors.HexColor('#8aa4bf'))]))
    story.append(table)
    story.append(Spacer(1, 14))

add_section('1. Bus stop master', 'stop_master_demographics.csv', stop)
add_section('2. Road segment master', 'segment_master_demographics.csv', segment)
story.append(Paragraph('Sources and definitions', styles['Heading1']))
story.append(Paragraph('Project notebook: tempe_bus_stops_eda.ipynb and scripts/build_notebook.py. Demographic join: scripts/build_demographic_join.py. Census: 2024 ACS 5-year detailed tables B01003, B19013, B25044 and B08301; 2024 TIGER/Line block groups.', styles['BodyText']))
OUT.parent.mkdir(parents=True, exist_ok=True)
def footer(canvas, doc):
    canvas.setFont('Helvetica', 8); canvas.setFillColor(colors.grey)
    canvas.drawRightString(560, 28, f'Tempe transit data dictionary | {doc.page}')
SimpleDocTemplate(str(OUT), pagesize=(612,792), leftMargin=48, rightMargin=48, topMargin=42, bottomMargin=45, title='Tempe transit data dictionary').build(story, onFirstPage=footer, onLaterPages=footer)
print(OUT)
