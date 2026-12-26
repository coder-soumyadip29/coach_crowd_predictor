self.addEventListener("push", (event) => {
    const data = event.data ? event.data.json() : {};
    event.waitUntil(
        self.registration.showNotification(data.title || "CoachCrowd • Seat Swap", {
            body: data.body || "A co-passenger on your train requested a seat swap.",
            data: { url: data.url || "/?section=swap" },
        })
    );
});

self.addEventListener("notificationclick", (event) => {
    event.notification.close();
    const targetUrl = event.notification.data?.url || "/?section=swap";
    event.waitUntil(clients.openWindow(targetUrl));
});