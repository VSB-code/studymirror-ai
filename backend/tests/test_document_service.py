from app.services.document_service import clean_topic_name


def test_clean_topic_name_adds_acronyms_for_known_topics():
    assert clean_topic_name("CodeDivision Multiple Access") == (
        "Code Division Multiple Access (CDMA)"
    )
    assert clean_topic_name("TimeDivision Multiple Access") == (
        "Time Division Multiple Access (TDMA)"
    )
    assert clean_topic_name("Carrier Sense Multiple Access") == (
        "Carrier Sense Multiple Access (CSMA)"
    )


def test_clean_topic_name_collapses_whitespace_and_preserves_other_names():
    assert clean_topic_name("  Wireless   Communication ") == "Wireless Communication"
