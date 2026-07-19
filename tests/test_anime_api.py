from servers.anime_api import normalize_anime


def test_normalize_anime_handles_nested_fields() -> None:
    result = normalize_anime(
        {
            "id": 1,
            "title": {"romaji": "Cowboy Bebop", "english": "Cowboy Bebop"},
            "averageScore": 86,
            "description": "Space bounty hunters.<br><br><i>See you, space cowboy.</i>",
            "genres": ["Action", "Sci-Fi"],
            "studios": {"nodes": [{"name": "Sunrise"}]},
            "coverImage": {"extraLarge": "https://example.com/image.jpg"},
        }
    )

    assert result["title"] == "Cowboy Bebop"
    assert result["genres"] == ["Action", "Sci-Fi"]
    assert result["studios"] == ["Sunrise"]
    assert result["image_url"] == "https://example.com/image.jpg"
    assert result["score"] == 8.6
    assert result["synopsis"] == "Space bounty hunters.\n\nSee you, space cowboy."


def test_normalize_anime_tolerates_missing_nested_fields() -> None:
    result = normalize_anime({"title": {"romaji": "Example"}})

    assert result["genres"] == []
    assert result["studios"] == []
    assert result["image_url"] is None
