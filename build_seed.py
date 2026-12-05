"""Generates seed/seed_reports.json. All data is FICTIONAL. hours_ago is relative to seed load time."""
import json
# id, group, lang, text, normalized, category, issue_type, lat, lng, hours_ago, status
R = [
("r01","G1","en","Water is standing on Lakeview Road junction after rain, vehicles cannot pass.","Water logging at Lakeview Road junction after rain, vehicles unable to pass.","roads","waterlogging",12.97160,77.59460,30,"submitted"),
("r02","G1","kn","ಲೇಕ್‌ವ್ಯೂ ರಸ್ತೆ ಜಂಕ್ಷನ್‌ನಲ್ಲಿ ಮಳೆ ನೀರು ನಿಂತಿದೆ, ವಾಹನಗಳು ಹೋಗಲು ಆಗುತ್ತಿಲ್ಲ.","Rain water standing at Lakeview Road junction, vehicles cannot pass.","roads","waterlogging",12.97165,77.59465,29,"submitted"),
("r03","G1","hi","लेकव्यू रोड चौराहे पर बारिश का पानी भरा है, गाड़ियां नहीं निकल पा रही हैं।","Rain water has filled Lakeview Road junction, vehicles cannot get through.","roads","waterlogging",12.97158,77.59455,28,"submitted"),
("r04","G2","en","Sewage is overflowing from a manhole near Lakeview bus stop, bad smell.","Sewage overflowing from manhole near Lakeview bus stop, bad smell.","drainage_sewage","sewage_overflow",12.97240,77.59500,26,"submitted"),
("r05","G2","en","Manhole near Lakeview bus stop is overflowing with dirty water and smells.","Manhole near Lakeview bus stop overflowing with dirty sewage water, smell.","drainage_sewage","sewage_overflow",12.97243,77.59503,25,"submitted"),
("r06","G3","en","Large pothole on Temple Street, two-wheelers are skidding.","Large pothole on Temple Street causing two-wheelers to skid.","roads","road_damage",12.98000,77.60000,20,"submitted"),
("r07","G3","kn","ದೇವಸ್ಥಾನ ರಸ್ತೆಯಲ್ಲಿ ದೊಡ್ಡ ಗುಂಡಿ ಇದೆ, ದ್ವಿಚಕ್ರ ವಾಹನಗಳು ಜಾರುತ್ತಿವೆ.","Big pothole on Temple Street, two-wheelers skidding.","roads","road_damage",12.98003,77.60003,19.5,"submitted"),
("r08","G4","en","Water is leaking from a pipe near Temple Street corner and flowing on the road.","Water leaking from pipe near Temple Street corner, flowing onto road.","water","water_leakage",12.98060,77.60030,18,"submitted"),
("r09","G4","hi","मंदिर रोड के कोने पर पाइप से पानी रिस रहा है और सड़क पर बह रहा है।","Water seeping from pipe at Temple Street corner, flowing on the road.","water","water_leakage",12.98062,77.60032,17,"submitted"),
("r10","G5","en","Garbage piled up near Market Lane, not collected for a week.","Garbage piled up near Market Lane, uncollected for a week.","sanitation","garbage",12.96500,77.59000,40,"submitted"),
("r11","G5","en","Market Lane has heaps of rubbish and nobody has cleared it in days.","Heaps of rubbish on Market Lane, not cleared for days.","sanitation","garbage",12.96503,77.59003,39,"submitted"),
("r12","G6","en","The drain beside Market Lane is blocked and dirty water is stagnating.","Drain beside Market Lane blocked, dirty water stagnating.","drainage_sewage","blocked_drain",12.96550,77.59050,36,"submitted"),
("r13","G6","kn","ಮಾರ್ಕೆಟ್ ಲೇನ್ ಬಳಿಯ ಚರಂಡಿ ಕಟ್ಟಿಕೊಂಡಿದೆ, ಕೊಳಕು ನೀರು ನಿಂತಿದೆ.","Drain near Market Lane is blocked, dirty water stagnating.","drainage_sewage","blocked_drain",12.96553,77.59053,35,"submitted"),
("r14","r14","en","Streetlight not working near Lakeview Road, very dark at night.","Streetlight not working near Lakeview Road, dark at night.","lighting","streetlight_outage",12.97180,77.59480,30,"submitted"),
("r15","r15","en","Stray dogs gathering near Temple Street and chasing people.","Stray dogs gathering near Temple Street chasing pedestrians.","other","other",12.98020,77.60010,19,"submitted"),
("r16","r16","en","Footpath tiles are broken and uneven near Lakeview Road.","Broken uneven footpath tiles near Lakeview Road.","roads","road_damage",12.97170,77.59470,27,"submitted"),
("r17","r17","en","Water is standing on Lakeview Road junction after rain, vehicles cannot pass.","Water logging at Lakeview Road junction after rain, vehicles unable to pass.","roads","waterlogging",13.01000,77.63000,30,"submitted"),
("r18","r18","en","Water leaking from pipe near Temple Street, road is wet.","Water leaking from pipe near Temple Street, road wet.","water","water_leakage",12.98010,77.60010,240,"submitted"),
("r19","r19","en","Pipe burst and water leaking on Hill View Road.","Pipe burst, water leaking on Hill View Road.","water","water_leakage",12.98600,77.60500,19,"submitted"),
("r20","r20","en","Streetlights on Garden Road are off again, the whole stretch is dark.","Streetlights off on Garden Road, whole stretch dark.","lighting","streetlight_outage",12.95002,77.57002,48,"submitted"),
("r21","r21","en","Low water pressure in our colony since morning.","Low water pressure in the colony since morning.","water","other",13.02000,77.64000,30,"submitted"),
("r22","r22","en","Garbage dumped on the empty plot on Mill Road.","Garbage dumped on empty plot on Mill Road.","sanitation","garbage",12.97502,77.58002,20,"submitted"),
("r23","r23","hi","बगीचे के पास स्ट्रीट लाइट खराब है, रात में अंधेरा रहता है।","Streetlight near the park is faulty, dark at night.","lighting","streetlight_outage",12.94000,77.62000,12,"submitted"),
("r24","r24","kn","ನಮ್ಮ ಬಡಾವಣೆಯಲ್ಲಿ ನಲ್ಲಿಯಲ್ಲಿ ನೀರು ಬರುತ್ತಿಲ್ಲ.","No water coming from taps in our locality.","water","other",12.93000,77.55000,10,"submitted"),
("r25","r25","en","Overflowing public dustbin at the bus depot entrance.","Overflowing public dustbin at bus depot entrance.","sanitation","garbage",12.99000,77.56000,8,"submitted"),
# historical resolved
("h01","H1","en","Blocked drain beside Market Lane, water stagnating.","Drain beside Market Lane blocked, water stagnating.","drainage_sewage","blocked_drain",12.96550,77.59050,720,"resolved"),
("h02","H2","en","Streetlights not working on Garden Road.","Streetlights not working on Garden Road.","lighting","streetlight_outage",12.95000,77.57000,480,"resolved"),
("h03","H3","en","Very low water pressure in Hill colony.","Very low water pressure in Hill colony.","water","other",12.99000,77.61000,400,"resolved"),
("h04","H4","en","Pothole on Mill Road near the school.","Pothole on Mill Road near the school.","roads","road_damage",12.97500,77.58000,600,"resolved"),
]
HIST_RESOLVED_HOURS_AGO = {"H1":480,"H2":360,"H3":240,"H4":500}
keys = "id group language original_text normalized_text category issue_type lat lng hours_ago status".split()
reports = [dict(zip(keys,r)) for r in R]
truth = {
 "duplicate_pairs": [["r01","r02"],["r01","r03"],["r02","r03"],["r04","r05"],["r06","r07"],["r08","r09"],["r10","r11"],["r12","r13"]],
 "dependency_links": [["G1","G2","R1_ROAD_WATERLOG_SEWAGE"],["G3","G4","R2_ROAD_WATER_LEAK"],["G5","G6","R3_GARBAGE_BLOCKED_DRAIN"]],
 "recurrences": [["G6","H1"],["r20","H2"]],
 "notes": {
  "r16":"same category within 100m of G1 but different text: must NOT be a duplicate",
  "r17":"identical text to r01 but ~5km away: NOT duplicate, NOT dependency",
  "r18":"compatible with G3 by rule but ~10 days old: NOT dependency (time)",
  "r19":"compatible with G3 by rule but ~650m away: NOT dependency (distance)",
  "r14,r15":"nearby, no compatible rule: NOT dependency",
  "r21":"same category as H3 but ~4km away: NOT recurrence",
  "r22":"near H4 but different category: NOT recurrence"}}
with open("seed/seed_reports.json", "w", encoding="utf-8") as seed_file:
    json.dump({"reports":reports,"historical_resolved_hours_ago":HIST_RESOLVED_HOURS_AGO,"ground_truth":truth,"fictional":True},
              seed_file,ensure_ascii=False,indent=1)
print(len(reports),"reports")
