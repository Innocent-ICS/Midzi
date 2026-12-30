from django.utils.cache import add_never_cache_headers


def private_responses(get_response):
    """Only WhiteNoise's public assets may be stored by a browser."""
    def middleware(request):
        response = get_response(request)
        add_never_cache_headers(response)
        response["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; object-src 'none'; "
            "base-uri 'none'; form-action 'self'"
        )
        return response

    return middleware
