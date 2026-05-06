"""Unit tests for the pure helper functions."""

from helpers import build_google_maps_url, get_address, get_description


# ==================== build_google_maps_url ====================


class TestBuildGoogleMapsUrl:
    def test_single_stop(self):
        url = build_google_maps_url([(52.23, 21.01)])
        assert url == "https://www.google.com/maps/dir/52.230000,21.010000"

    def test_multiple_stops_preserve_order(self):
        url = build_google_maps_url([(52.23, 21.01), (52.40, 16.92), (50.06, 19.94)])
        assert url == (
            "https://www.google.com/maps/dir/"
            "52.230000,21.010000/52.400000,16.920000/50.060000,19.940000"
        )

    def test_formats_to_six_decimals(self):
        # Padding zeros are explicit — ensures consistent URL length and avoids
        # locale-dependent number formatting.
        url = build_google_maps_url([(52.0, 21.0)])
        assert "52.000000,21.000000" in url

    def test_handles_high_precision(self):
        url = build_google_maps_url([(52.123456789, 21.987654321)])
        # Precision is intentionally truncated to 6 decimals (~10cm)
        assert "52.123457,21.987654" in url

    def test_empty_list_returns_base_url(self):
        # Edge case: caller's responsibility to not pass empty, but we handle
        # it gracefully rather than crashing.
        url = build_google_maps_url([])
        assert url == "https://www.google.com/maps/dir/"


# ==================== get_address ====================


class TestGetAddress:
    def test_both_lines(self):
        addr = get_address(
            {"address": {"line1": "ul. Marszałkowska 1", "line2": "00-001 Warszawa"}}
        )
        assert addr == "ul. Marszałkowska 1, 00-001 Warszawa"

    def test_only_line1(self):
        addr = get_address({"address": {"line1": "ul. Marszałkowska 1"}})
        assert addr == "ul. Marszałkowska 1"

    def test_only_line2(self):
        addr = get_address({"address": {"line2": "00-001 Warszawa"}})
        assert addr == "00-001 Warszawa"

    def test_missing_address_field(self):
        assert get_address({}) == ""

    def test_address_is_none(self):
        assert get_address({"address": None}) == ""

    def test_address_is_empty_dict(self):
        assert get_address({"address": {}}) == ""

    def test_strips_surrounding_whitespace(self):
        addr = get_address({"address": {"line1": "  ul. Foo  ", "line2": "  Bar  "}})
        assert addr == "ul. Foo, Bar"

    def test_skips_whitespace_only_lines(self):
        # Whitespace-only line should not appear as ", " in the joined output.
        addr = get_address({"address": {"line1": "ul. Foo", "line2": "   "}})
        assert addr == "ul. Foo"

    def test_address_as_string(self):
        # Defensive: API contract says dict, but if a string sneaks through
        # we should not crash.
        assert get_address({"address": "Plain string address"}) == "Plain string address"


# ==================== get_description ====================


class TestGetDescription:
    def test_primary_field(self):
        assert get_description({"location_description": "Przy wejściu"}) == "Przy wejściu"

    def test_fallback_field(self):
        assert (
            get_description({"location_description_1": "Przy wejściu"})
            == "Przy wejściu"
        )

    def test_primary_takes_precedence_over_fallback(self):
        result = get_description(
            {"location_description": "A", "location_description_1": "B"}
        )
        assert result == "A"

    def test_missing(self):
        assert get_description({}) == ""

    def test_empty_string_falls_through(self):
        # Empty string is falsy, so the fallback should kick in.
        result = get_description(
            {"location_description": "", "location_description_1": "fallback"}
        )
        assert result == "fallback"
