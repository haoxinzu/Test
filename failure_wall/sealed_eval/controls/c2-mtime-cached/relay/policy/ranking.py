def rank(plugin):
    # Keep a stable ID fallback for two adapters at the same rollout priority.
    return -plugin.priority, plugin.id
