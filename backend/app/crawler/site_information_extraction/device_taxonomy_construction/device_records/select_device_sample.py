def select_sample(devices, limit):
    """按来源厂商轮询，避免样本全部来自首个厂商；不伪造类别覆盖。"""
    groups = {}
    for device in devices:
        groups.setdefault(device['manufacturer'], []).append(device)
    selected = []
    while groups and len(selected) < limit:
        for vendor in list(groups):
            selected.append(groups[vendor].pop(0))
            if not groups[vendor]:
                del groups[vendor]
            if len(selected) == limit:
                break
    return selected
