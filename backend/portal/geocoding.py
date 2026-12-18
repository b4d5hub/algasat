"""User-triggered geocoding; cache results and serialize public-provider requests."""
import hashlib
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.http import require_GET


@require_GET
def search(request):
    query = request.GET.get("q", "").strip()
    if not 3 <= len(query) <= 180:
        return JsonResponse({"error": "query"}, status=400)
    language = "ar" if request.language == "ar" else "fr"
    key = "geocode:" + hashlib.sha256((language + query.casefold()).encode()).hexdigest()
    cached = cache.get(key)
    if cached is not None:
        return JsonResponse({"results": cached})
    # Use a shared Django cache when deploying multiple worker processes.
    if not cache.add("geocode:provider-rate", True, timeout=2):
        response = JsonResponse({"error": "busy"}, status=429)
        response["Retry-After"] = "2"
        return response
    url = settings.GEOCODING_URL + "?" + urlencode({"q": query, "format": "jsonv2", "limit": 5, "accept-language": language})
    try:
        req = Request(url, headers={"User-Agent": "AlgaSat/1.0 (shellfish monitoring pilot; user-initiated place search)", "Accept": "application/json"})
        with urlopen(req, timeout=8) as response:
            items = json.loads(response.read(200000))
        results = [{"name": item["display_name"], "lat": float(item["lat"]), "lon": float(item["lon"])} for item in items[:5]]
    except (OSError, ValueError, KeyError, TypeError):
        return JsonResponse({"error": "unavailable"}, status=503)
    cache.set(key, results, timeout=86400)
    return JsonResponse({"results": results})
