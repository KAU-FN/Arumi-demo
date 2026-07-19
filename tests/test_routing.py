import pytest

from host.routing import route_prompt


@pytest.mark.parametrize(
    ("prompt", "expected"),
    [
        ("Frieren", "Frieren"),
        ("애니메이션 진격의 거인 정보 알려줘", "진격의 거인"),
        ('"Cowboy Bebop" 찾아줘', "Cowboy Bebop"),
    ],
)
def test_route_prompt(prompt: str, expected: str) -> None:
    route = route_prompt(prompt)
    assert route.tool_name == "search_anime"
    assert route.arguments == {"title": expected, "limit": 5}


def test_route_prompt_rejects_empty_input() -> None:
    with pytest.raises(ValueError):
        route_prompt("  ")

