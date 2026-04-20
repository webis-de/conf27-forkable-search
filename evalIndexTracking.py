import json

with open("C:/Users/Anwender/ir_runs/cranfield/pagefind-tracking.json", "r", encoding="utf-8") as f:
    data = json.load(f)

cpu = json.loads(data["6"][1])
ram = json.loads(data["22"][1])

cpu_avg = sum(cpu["timeseries"]["values"]) / len(cpu["timeseries"]["values"])
ram_avg = sum(ram["timeseries"]["values"]) / len(ram["timeseries"]["values"])

summary = {
    "cpu_max": cpu["max"],
    "cpu_avg": cpu_avg,
    "ram_max": ram["max"],
    "ram_avg": ram_avg,
}

print(summary)