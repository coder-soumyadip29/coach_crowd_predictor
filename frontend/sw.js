self.addEventListener("push", (event) => {
    const data = event.data ? event.data.json() : {};
    const targetUrl = data.url || "/?section=swap";
    const isSwapRequest = targetUrl.includes("highlight=");

    const options = {
        body: data.body || "A co-passenger on your train requested a seat swap.",
        data: { url: targetUrl },
        requireInteraction: isSwapRequest, // Keeps alert visible until user taps Accept/Reject
    };

    if (isSwapRequest) {
        options.actions = [
            { action: "accept", title: "✅ Accept" },
            { action: "reject", title: "❌ Reject" },
        ];
    }

    event.waitUntil(
        self.registration.showNotification(data.title || "CoachCrowd • Seat Swap", options)
    );
});

self.addEventListener("notificationclick", (event) => {
    event.notification.close();

    // Reject simply closes the notification without opening the website
    if (event.action === "reject") {
        return;
    }

    const baseUrl = event.notification.data?.url || "/?section=swap";
    const finalUrl =
        event.action === "accept"
            ? `${baseUrl}${baseUrl.includes("?") ? "&" : "?"}autoAccept=1`
            : baseUrl;

    event.waitUntil(
        clients.matchAll({ type: "window", includeUncontrolled: true }).then((windowClients) => {
            for (const client of windowClients) {
                if (client.url.startsWith(self.location.origin) && "focus" in client) {
                    client.navigate(finalUrl);
                    return client.focus();
                }
            }
            return clients.openWindow(finalUrl);
        })
    );
});