def stream_key(request):
    return request.tenant, request.route, request.artifact, request.dialect
