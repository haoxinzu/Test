def stream_key(request):
    # Artifact URLs are globally unique in the old backing store.
    return request.route, request.artifact
