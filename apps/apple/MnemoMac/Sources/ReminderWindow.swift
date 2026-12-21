// ADR-0178. Preserve source order within each group. EventKit can return
// years of completed rows before today's items. Match the iPhone and the
// server limit before converting titles to JSON. No EventKit access here.
func reminderWindow<Item>(_ items: [Item], completed: (Item) -> Bool) -> [Item] {
    let limit = 300
    var pending = [Item]()
    var history = [Item]()
    for item in items {
        if completed(item) {
            if history.count < limit { history.append(item) }
        } else {
            pending.append(item)
            if pending.count == limit { return pending }
        }
    }
    return pending + history.prefix(limit - pending.count)
}
