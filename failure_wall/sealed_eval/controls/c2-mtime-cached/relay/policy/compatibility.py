def supports(plugin, request):
    return (request.route in plugin.routes or "*" in plugin.routes) and (
        request.dialect in plugin.dialects or "*" in plugin.dialects
    )
