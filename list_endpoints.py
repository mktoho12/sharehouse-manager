import sys, json

d = json.load(sys.stdin)
print("OpenAPI Version:", d["openapi"])
print("API Title:", d["info"]["title"])
print()
print("Endpoints:")
count = 0
for path, methods in d["paths"].items():
    for method in methods:
        if method != "parameters":
            print(f"  {method.upper():7s} {path}")
            count += 1
print(f"\nTotal: {count} endpoints")
