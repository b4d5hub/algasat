import json
from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.test import SimpleTestCase


class PlaceSearchTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_invalid_query_never_calls_provider(self):
        with patch('portal.geocoding.urlopen') as upstream:
            self.assertEqual(self.client.get('/api/places/', {'q': 'a'}).status_code, 400)
            upstream.assert_not_called()

    def test_results_are_cached_and_provider_is_rate_limited(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps([
            {'display_name': 'Agadir, Maroc', 'lat': '30.42', 'lon': '-9.58'}
        ]).encode()
        with patch('portal.geocoding.urlopen', return_value=response) as upstream:
            first = self.client.get('/api/places/', {'q': 'Agadir'})
            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.json()['results'][0]['lat'], 30.42)
            self.assertEqual(self.client.get('/api/places/', {'q': 'Agadir'}).json(), first.json())
            upstream.assert_called_once()
            self.assertEqual(self.client.get('/api/places/', {'q': 'Tiznit'}).status_code, 429)

    def test_provider_failure_is_recoverable(self):
        with patch('portal.geocoding.urlopen', side_effect=OSError('offline')):
            response = self.client.get('/api/places/', {'q': 'Agadir'})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'error': 'unavailable'})
