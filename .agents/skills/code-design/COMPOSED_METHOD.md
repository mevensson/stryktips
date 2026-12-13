# Composed Method

Compose a function or method from calls that read as steps at roughly the same
level of abstraction. The caller tells you *what* happens; the helpers tell you *how*.

## Describe, then compose

When Ruff reports `PLR0915` (too many statements), apply this procedure before
considering a suppression. Also use it for `C901` (high complexity), `PLR0912`
(too many branches), or when comments divide a function into logical steps.

1. Describe what the function does in plain English, one step per line.
2. Check **symmetry**. If one step describes a detail of another, move it under
   that step so the remaining steps read at the same level.
3. Give each step a **clear interface**. Choose a name, parameters and return
   type that explain the operation without reading its body.
4. Extract a helper for each meaningful step, reusing existing functions where
   possible. Check **cohesion**: each helper does one thing for its caller.
5. Compose the original function from those calls. Put helpers below their
   caller and repeat for any helper that still mixes levels.

## Example: fetch a Draw

Before, the reader has to follow HTTP status checks and JSON field access to
understand the overall flow:

```python
def fetch_draw(draw_number: int) -> Draw:
    url = f"{_API_DRAWS}/{draw_number}"
    response = requests.get(url, timeout=30)
    if response.status_code == _NOT_FOUND:
        raise DrawNotFoundError(f"Draw {draw_number} not found")
    response.raise_for_status()

    draw_data = response.json().get("draw", {})
    if draw_data is None:
        raise DrawNotFoundError(f"Draw {draw_number} not found")
    matches = [_parse_match(event) for event in draw_data.get("drawEvents", [])]

    return Draw(
        draw_number=draw_data.get("drawNumber", 0),
        matches=matches,
        draw_comment=draw_data.get("drawComment"),
        reg_close_time=_parse_datetime(draw_data.get("regCloseTime")),
    )
```

Describe the steps:

1. Request the Draw from Svenska Spel.
2. Extract the Draw data, treating both HTTP 404 and a null Draw as missing.
3. Parse the data into a Draw.

After, the function reads like that description:

```python
def fetch_draw(draw_number: int) -> Draw:
    response = _request_draw(draw_number)
    data = _extract_draw_data(response, draw_number)
    return _parse_draw(data)
```

**Review check:** Can you follow the steps without opening the helpers? If a
helper merely repeats the name of the operation it wraps, inline it. A short
function can still mix levels, and a lower statement count alone is no reason
to add indirection.

Reference: [Jorge Manrubia, *The Composed Method implementation pattern*](https://www.jorgemanrubia.com/2009/06/28/the-composed-method-implementation-pattern/).
