from app.learning.topic_analyzer import (
    ExtractedTopic,
    _normalize_and_deduplicate_topics,
    normalize_topic_name,
)


def test_normalize_topic_name_splits_camel_case_words():
    assert normalize_topic_name("CodeDivisionMultipleAccess") == "Code Division Multiple Access"
    assert normalize_topic_name("HTTPServerProtocol") == "HTTP Server Protocol"


def test_normalize_topic_name_preserves_acronyms_and_punctuation():
    assert normalize_topic_name("CDMAAndTDMA") == "CDMA And TDMA"
    assert normalize_topic_name("CSMA/CA IEEE 802.11 B+-tree") == "CSMA/CA IEEE 802.11 B+-tree"


def test_normalize_topic_name_collapses_whitespace_and_preserves_unicode():
    assert normalize_topic_name("  Cafe\u0301   Networks  ") == "Café Networks"
    assert normalize_topic_name("ÉcoleDeRéseaux") == "École De Réseaux"


def test_normalize_topic_name_handles_empty_and_long_names():
    assert normalize_topic_name(" \t\n ") == ""
    assert normalize_topic_name("A" * 205, max_length=200) == "A" * 200
    assert normalize_topic_name("Wireless Communication Fundamentals", max_length=20) == "Wireless"


def test_topic_deduplication_is_case_insensitive_and_preserves_distinct_terms():
    topics = [
        ExtractedTopic(name="CodeDivision", summary="Access method.", keywords=["code"]),
        ExtractedTopic(name="Code Division", summary="Duplicate title.", keywords=["division"]),
        ExtractedTopic(name="code division", summary="Case-only duplicate.", keywords=["access"]),
        ExtractedTopic(name="Code-Division", summary="A distinct label.", keywords=["hyphen"]),
    ]

    result = _normalize_and_deduplicate_topics(topics)

    assert [topic.name for topic in result] == ["Code Division", "Code-Division"]
    assert result[0].summary == "Access method."
    assert result[0].keywords == ["code", "division", "access"]


def test_topic_deduplication_returns_empty_for_no_candidates():
    assert _normalize_and_deduplicate_topics([]) == []

