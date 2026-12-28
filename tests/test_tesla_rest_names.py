"""The weekly check of Tesla's published names (``tesla_rest_names.py``).

Intent: the check reports any name not stored, and fails when a fetch is not
200 or a stored name is absent from its source, so an empty page cannot pass.
The page and Go excerpts are copied from Tesla's sources, styling removed.
"""

import unittest

from tesla_rest_names import check, docs_names, proxy_names

VEHICLE_PAGE = (
    '<h3 id="media-volume-up">media_volume_up</h3>'
    "<pre><code>POST /api/1/vehicles/{vin}/command/media_volume_up</code></pre>"
)
ENERGY_PAGE = (
    '<h3 id="backup-history">backup_history</h3>'
    "<pre><code>GET /api/1/energy_sites/{energy_site_id}/calendar_history"
    "?kind=backup&amp;start_date={start_date}&amp;end_date={end_date}"
    "&amp;period={period}&amp;time_zone={time_zone}</code></pre>"
    '<h3 id="products">products</h3>'
    "<pre><code>GET /api/1/products</code></pre>"
)
COMMAND_GO = """\
func ExtractCommandAction(ctx context.Context, command string, params RequestParameters) (func(*vehicle.Vehicle) error, error) {
	switch command {
	case "media_volume_up":
		return func(v *vehicle.Vehicle) error { return v.VolumeUp(ctx) }, nil
	case "actuate_trunk":
		if which, err := params.getString("which_trunk", false); err == nil {
			switch which {
			case "front":
				return func(v *vehicle.Vehicle) error { return v.OpenFrunk(ctx) }, nil
			}
		}
	}
}
"""
PAGES = {
    "vehicle-commands": VEHICLE_PAGE,
    "energy": ENERGY_PAGE,
    "command.go": COMMAND_GO,
}
STORED = {
    "docs_vehicle": ["media_volume_up"],
    "docs_energy": ["api/1/products", "calendar_history?kind=backup"],
    "proxy": ["actuate_trunk", "media_volume_up"],
}


def fetch(url: str) -> tuple[int, str]:
    return 200, PAGES[url.rsplit("/", 1)[1]]


class TeslaRestNamesTests(unittest.TestCase):
    def test_names_read_from_each_source(self) -> None:
        self.assertEqual(docs_names(VEHICLE_PAGE), {"media_volume_up"})
        self.assertEqual(
            docs_names(ENERGY_PAGE),
            {"calendar_history?kind=backup", "api/1/products"},
        )
        self.assertEqual(proxy_names(COMMAND_GO), {"media_volume_up", "actuate_trunk"})

    def test_matching_sources_pass(self) -> None:
        self.assertEqual(check(STORED, fetch), [])

    def test_a_published_name_not_stored_is_reported(self) -> None:
        problems = check({**STORED, "proxy": ["actuate_trunk"]}, fetch)

        self.assertEqual(problems, ["proxy: new name media_volume_up is not stored"])

    def test_a_stored_name_absent_from_its_source_fails(self) -> None:
        def empty_proxy(url: str) -> tuple[int, str]:
            return (200, "") if url.endswith("command.go") else fetch(url)

        problems = check(STORED, empty_proxy)

        self.assertEqual(len(problems), 2)
        self.assertIn("stored name actuate_trunk is no longer at", problems[0])
        self.assertIn("stored name media_volume_up is no longer at", problems[1])

    def test_a_fetch_that_is_not_200_fails(self) -> None:
        def forbidden_energy(url: str) -> tuple[int, str]:
            return (403, "") if url.endswith("/energy") else fetch(url)

        problems = check(STORED, forbidden_energy)

        self.assertEqual(len(problems), 1)
        self.assertIn("docs_energy: HTTP 403", problems[0])

    def test_a_fetch_that_times_out_fails_and_checks_the_rest(self) -> None:
        def slow_vehicle_page(url: str) -> tuple[int, str]:
            if url.endswith("vehicle-commands"):
                raise TimeoutError("timed out")
            return fetch(url)

        problems = check({**STORED, "proxy": ["actuate_trunk"]}, slow_vehicle_page)

        self.assertEqual(len(problems), 2)
        self.assertIn("docs_vehicle: could not fetch", problems[0])
        self.assertEqual(problems[1], "proxy: new name media_volume_up is not stored")

    def test_an_endpoint_in_unfamiliar_markup_fails(self) -> None:
        page = VEHICLE_PAGE + '<h3 id="new">new</h3><p>POST new</p>'

        def changed_page(url: str) -> tuple[int, str]:
            return (200, page) if url.endswith("vehicle-commands") else fetch(url)

        problems = check(STORED, changed_page)

        self.assertEqual(len(problems), 1)
        self.assertIn("do not pair up", problems[0])
