// Offline check for ADR-0178. From MnemoMac, compile this file together
// with Sources/ReminderWindow.swift using swiftc and run the test binary.
@main
struct ReminderWindowTests {
    static func main() {
        let past = Array(-800 ... -1)
        let active = Array(1 ... 400)
        func select(_ items: [Int]) -> [Int] {
            reminderWindow(items, completed: { $0 < 0 })
        }
        precondition(select([]).isEmpty)
        precondition(select(past) == Array(past.prefix(300)))
        precondition(select(past + [2, 1]) == [2, 1] + past.prefix(298))
        precondition(select(past + active) == Array(active.prefix(300)))
        precondition(select([-3, 5, -2, 5, 6, -1]) == [5, 5, 6, -3, -2, -1])
        print("Reminder window checks passed")
    }
}
