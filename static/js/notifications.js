
/*
 * =========================================================
 * MediCare HMS - Department-Aware Live Notifications
 * =========================================================
 *
 * HTTP:
 * GET  /notifications/?module=LABORATORY
 * POST /notifications/mark-read/<id>/
 * POST /notifications/mark-all-read/?module=LABORATORY
 *
 * WEBSOCKET:
 * WS   /ws/notifications/
 *
 * Department is configured using:
 * <body data-notification-module="LABORATORY">
 *
 * Supported modules:
 * LABORATORY, PHARMACY, BILLING, WARDS, CONSULTATIONS
 *
 * An empty module preserves the original all-notifications
 * behaviour.
 * =========================================================
 */

(() => {
    "use strict";

    const scriptElement = document.currentScript;

    const CONFIG = {
        listUrl: "/notifications/",

        markReadUrl: (id) =>
            `/notifications/mark-read/${encodeURIComponent(id)}/`,

        markAllReadUrl: "/notifications/mark-all-read/",

        websocketPath: "/ws/notifications/",

        reconnectBaseMs: 1000,
        reconnectMaxMs: 30000,
        reconnectJitterMs: 500,

        refreshIntervalMs: 60000,
        maxNotifications: 100
    };

    const state = {
        socket: null,
        reconnectTimer: null,
        refreshTimer: null,

        reconnectAttempt: 0,
        unreadCount: 0,

        notifications: new Map(),

        loading: false,
        connected: false,
        initialized: false,
        destroyed: false,
        markingAllRead: false,

        targetModule: ""
    };

    const elements = {
        toggle: null,
        dropdown: null,
        badge: null,
        list: null,
        markAll: null
    };

    document.addEventListener("DOMContentLoaded", init);

    // -----------------------------------------------------
    // INITIALIZATION
    // -----------------------------------------------------

    function init() {

        if (state.initialized) {
            return;
        }

        state.initialized = true;

        elements.toggle =
            document.getElementById("notification-toggle");

        elements.dropdown =
            document.getElementById("notification-dropdown");

        elements.badge =
            document.getElementById("notification-count");

        elements.list =
            document.getElementById("notification-list");

        elements.markAll =
            document.getElementById("mark-all-read");

        if (!elements.badge || !elements.list) {

            console.warn(
                "MediCare HMS: Notification HTML elements were not found."
            );

            return;
        }

        state.targetModule = getTargetModule();

        setupDropdown();
        setupMarkAllButton();

        updateBadge();

        loadNotifications().finally(() => {

            if (state.destroyed) {
                return;
            }

            connectWebSocket();
            startPeriodicRefresh();
        });

        document.addEventListener(
            "visibilitychange",
            handleVisibilityChange
        );

        window.addEventListener(
            "beforeunload",
            cleanup
        );
    }

    function getTargetModule() {

        const module =
            document.body?.dataset.notificationModule ||
            elements.list?.dataset.notificationModule ||
            elements.toggle?.dataset.notificationModule ||
            scriptElement?.dataset.notificationModule ||
            "";

        return String(module).trim().toUpperCase();
    }

    // -----------------------------------------------------
    // URL BUILDERS
    // -----------------------------------------------------

    function getFeedUrl() {

        const url = new URL(
            CONFIG.listUrl,
            window.location.origin
        );

        if (state.targetModule) {
            url.searchParams.set(
                "module",
                state.targetModule
            );
        }

        return `${url.pathname}${url.search}`;
    }

    function getMarkAllUrl() {

        const url = new URL(
            CONFIG.markAllReadUrl,
            window.location.origin
        );

        if (state.targetModule) {
            url.searchParams.set(
                "module",
                state.targetModule
            );
        }

        return `${url.pathname}${url.search}`;
    }

    // -----------------------------------------------------
    // DROPDOWN
    // -----------------------------------------------------

    function setupDropdown() {

        if (!elements.toggle || !elements.dropdown) {
            return;
        }

        elements.toggle.addEventListener("click", (event) => {

            event.preventDefault();
            event.stopPropagation();

            const isOpen =
                elements.dropdown.classList.toggle("show");

            elements.toggle.setAttribute(
                "aria-expanded",
                String(isOpen)
            );
        });

        document.addEventListener("click", (event) => {

            if (
                !elements.dropdown.contains(event.target) &&
                !elements.toggle.contains(event.target)
            ) {
                closeDropdown();
            }
        });

        document.addEventListener("keydown", (event) => {

            if (event.key === "Escape") {
                closeDropdown();
            }
        });
    }

    function closeDropdown() {

        if (!elements.dropdown || !elements.toggle) {
            return;
        }

        elements.dropdown.classList.remove("show");

        elements.toggle.setAttribute(
            "aria-expanded",
            "false"
        );
    }

    // -----------------------------------------------------
    // CSRF
    // -----------------------------------------------------

    function getCookie(name) {

        const cookie = document.cookie
            .split(";")
            .map((part) => part.trim())
            .find((part) => part.startsWith(`${name}=`));

        return cookie
            ? decodeURIComponent(
                cookie.substring(name.length + 1)
            )
            : "";
    }

    function csrfToken() {

        return (
            getCookie("csrftoken") ||
            document.querySelector(
                'input[name="csrfmiddlewaretoken"]'
            )?.value ||
            ""
        );
    }

    // -----------------------------------------------------
    // HTTP REQUESTS
    // -----------------------------------------------------

    async function requestJson(url, options = {}) {

        const method =
            (options.method || "GET").toUpperCase();

        const headers = {
            "X-Requested-With": "XMLHttpRequest",
            "Accept": "application/json",
            ...(options.headers || {})
        };

        if (method !== "GET" && method !== "HEAD") {

            const token = csrfToken();

            if (token) {
                headers["X-CSRFToken"] = token;
            }
        }

        const response = await fetch(url, {
            credentials: "same-origin",
            ...options,
            method,
            headers
        });

        if (!response.ok) {

            let errorMessage =
                `Request failed (${response.status})`;

            try {

                const errorData = await response.json();

                errorMessage =
                    errorData.error ||
                    errorData.message ||
                    errorMessage;

            } catch (_) {
                // Retain the original HTTP error.
            }

            throw new Error(errorMessage);
        }

        if (response.status === 204) {
            return {};
        }

        return response.json();
    }

    // -----------------------------------------------------
    // NORMALIZE NOTIFICATION
    // -----------------------------------------------------

    function normalizeNotification(raw) {

        if (
            !raw ||
            raw.id === undefined ||
            raw.id === null
        ) {
            return null;
        }

        return {
            id: String(raw.id),

            title: raw.title || "Notification",

            message: raw.message || "",

            type:
                raw.notification_type ||
                raw.type ||
                "",

            source_module:
                String(raw.source_module || "").toUpperCase(),

            target_module:
                String(raw.target_module || "").toUpperCase(),

            reference_id:
                raw.reference_id ?? null,

            url:
                raw.url || "",

            created_at:
                raw.created_at || "",

            is_read:
                raw.is_read === true ||
                raw.is_read === 1 ||
                raw.is_read === "true"
        };
    }

    function belongsToCurrentModule(notification) {

        if (!state.targetModule) {
            return true;
        }

        // Do not display unassigned or incorrectly routed
        // notifications on a department-specific dashboard.
        return (
            notification.target_module === state.targetModule
        );
    }

    // -----------------------------------------------------
    // LOAD NOTIFICATIONS
    // -----------------------------------------------------

    async function loadNotifications() {

        if (state.loading || state.destroyed) {
            return;
        }

        state.loading = true;

        try {

            const data = await requestJson(getFeedUrl());

            const items = Array.isArray(data.notifications)
                ? data.notifications
                : [];

            const liveNotifications =
                new Map(state.notifications);

            const refreshedNotifications = new Map();

            items.forEach((raw) => {

                const notification =
                    normalizeNotification(raw);

                if (
                    !notification ||
                    !belongsToCurrentModule(notification)
                ) {
                    return;
                }

                const existing =
                    liveNotifications.get(notification.id);

                // Preserve a successful local read operation.
                if (existing && existing.is_read) {
                    notification.is_read = true;
                }

                refreshedNotifications.set(
                    notification.id,
                    notification
                );
            });

            // Preserve notifications received while the
            // HTTP request was in progress.
            liveNotifications.forEach((notification, id) => {

                if (
                    belongsToCurrentModule(notification) &&
                    !refreshedNotifications.has(id)
                ) {
                    refreshedNotifications.set(
                        id,
                        notification
                    );
                }
            });

            state.notifications = refreshedNotifications;

            sortNotifications();
            trimNotifications();

            // The backend count includes all unread records,
            // not just the 30 displayed in the dropdown.
            if (
                Number.isFinite(Number(data.unread_count))
            ) {
                state.unreadCount = Math.max(
                    0,
                    Number(data.unread_count)
                );
            } else {
                recalculateUnreadCount();
            }

            renderNotifications();
            updateBadge();

        } catch (error) {

            console.error(
                "MediCare HMS: Unable to load notifications:",
                error
            );

            if (!state.notifications.size) {
                showMessage(
                    "Unable to load notifications. Please try again."
                );
            }

        } finally {
            state.loading = false;
        }
    }

    // -----------------------------------------------------
    // SORT AND LIMIT
    // -----------------------------------------------------

    function sortNotifications() {

        const sorted = [
            ...state.notifications.values()
        ].sort((a, b) => {

            const dateA =
                new Date(a.created_at).getTime() || 0;

            const dateB =
                new Date(b.created_at).getTime() || 0;

            return dateB - dateA;
        });

        state.notifications = new Map(
            sorted.map((notification) => [
                notification.id,
                notification
            ])
        );
    }

    function trimNotifications() {

        const entries = [
            ...state.notifications.entries()
        ];

        if (entries.length <= CONFIG.maxNotifications) {
            return;
        }

        state.notifications = new Map(
            entries.slice(0, CONFIG.maxNotifications)
        );
    }

    function recalculateUnreadCount() {

        state.unreadCount = [
            ...state.notifications.values()
        ].filter(
            (notification) => !notification.is_read
        ).length;
    }

    // -----------------------------------------------------
    // RENDER
    // -----------------------------------------------------

    function renderNotifications() {

        if (!elements.list) {
            return;
        }

        elements.list.replaceChildren();

        const notifications = [
            ...state.notifications.values()
        ];

        if (!notifications.length) {
            showMessage("No notifications yet.");
            return;
        }

        notifications.forEach((notification) => {

            elements.list.appendChild(
                createNotificationElement(notification)
            );
        });
    }

    function createNotificationElement(notification) {

        const item = document.createElement("div");

        item.className =
            `notification-item ${
                notification.is_read
                    ? "is-read"
                    : "is-unread bg-light"
            }`;

        item.dataset.notificationId =
            notification.id;

        item.setAttribute("role", "button");
        item.setAttribute("tabindex", "0");

        item.setAttribute(
            "aria-label",
            `${notification.title}. ${notification.message}`
        );

        const title = document.createElement("div");

        title.className =
            "notification-title fw-semibold";

        title.textContent = notification.title;

        const message = document.createElement("div");

        message.className = "notification-message";
        message.textContent = notification.message;

        const date = document.createElement("small");

        date.className =
            "notification-date text-muted";

        date.textContent =
            formatDate(notification.created_at);

        item.append(title, message, date);

        item.addEventListener("click", () => {
            openNotification(notification);
        });

        item.addEventListener("keydown", (event) => {

            if (
                event.key === "Enter" ||
                event.key === " "
            ) {
                event.preventDefault();
                openNotification(notification);
            }
        });

        return item;
    }

    function showMessage(message) {

        if (!elements.list) {
            return;
        }

        elements.list.replaceChildren();

        const empty = document.createElement("div");

        empty.className =
            "notification-empty text-muted p-3 text-center";

        empty.textContent = message;

        elements.list.appendChild(empty);
    }

    // -----------------------------------------------------
    // DATE
    // -----------------------------------------------------

    function formatDate(value) {

        if (!value) {
            return "";
        }

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return String(value);
        }

        return date.toLocaleString();
    }

    // -----------------------------------------------------
    // BADGE
    // -----------------------------------------------------

    function updateBadge() {

        if (!elements.badge) {
            return;
        }

        const count = Math.max(
            0,
            state.unreadCount
        );

        elements.badge.textContent =
            count > 99 ? "99+" : String(count);

        elements.badge.style.display =
            count > 0 ? "inline-flex" : "none";

        elements.badge.setAttribute(
            "aria-label",
            `${count} unread notifications`
        );

        if (elements.toggle) {

            elements.toggle.setAttribute(
                "aria-label",
                `Notifications, ${count} unread`
            );
        }
    }

    // -----------------------------------------------------
    // OPEN NOTIFICATION
    // -----------------------------------------------------

    async function openNotification(notification) {

        if (!notification) {
            return;
        }

        if (!notification.is_read) {

            const success =
                await markAsRead(notification.id);

            if (!success) {
                return;
            }
        }

        if (!notification.url) {
            return;
        }

        try {

            const target = new URL(
                notification.url,
                window.location.origin
            );

            if (
                target.origin !== window.location.origin ||
                !["http:", "https:"].includes(target.protocol)
            ) {
                console.warn(
                    "Blocked unsafe notification URL:",
                    notification.url
                );

                return;
            }

            window.location.assign(target.href);

        } catch (error) {

            console.error(
                "Invalid notification URL:",
                error
            );
        }
    }

    // -----------------------------------------------------
    // MARK ONE AS READ
    // -----------------------------------------------------

    async function markAsRead(id) {

        const notification =
            state.notifications.get(String(id));

        if (!notification || notification.is_read) {
            return true;
        }

        try {

            await requestJson(
                CONFIG.markReadUrl(id),
                {
                    method: "POST"
                }
            );

            notification.is_read = true;

            state.notifications.set(
                notification.id,
                notification
            );

            state.unreadCount = Math.max(
                0,
                state.unreadCount - 1
            );

            updateBadge();

            const node = elements.list.querySelector(
                `[data-notification-id="${CSS.escape(
                    notification.id
                )}"]`
            );

            if (node) {

                node.classList.remove(
                    "bg-light",
                    "is-unread"
                );

                node.classList.add("is-read");
            }

            return true;

        } catch (error) {

            console.error(
                "Unable to mark notification as read:",
                error
            );

            return false;
        }
    }

    // -----------------------------------------------------
    // MARK ALL AS READ
    // -----------------------------------------------------

    function setupMarkAllButton() {

        if (!elements.markAll) {
            return;
        }

        elements.markAll.addEventListener(
            "click",
            markAllAsRead
        );
    }

    async function markAllAsRead() {

        if (
            !elements.markAll ||
            state.markingAllRead
        ) {
            return;
        }

        state.markingAllRead = true;
        elements.markAll.disabled = true;

        try {

            await requestJson(
                getMarkAllUrl(),
                {
                    method: "POST"
                }
            );

            // Only the notifications currently loaded for
            // this department are updated locally.
            state.notifications.forEach((notification) => {
                notification.is_read = true;
            });

            state.unreadCount = 0;

            updateBadge();
            renderNotifications();

        } catch (error) {

            console.error(
                "Unable to mark notifications as read:",
                error
            );

        } finally {

            state.markingAllRead = false;
            elements.markAll.disabled = false;
        }
    }

    // -----------------------------------------------------
    // LIVE NOTIFICATION
    // -----------------------------------------------------

    function addLiveNotification(raw) {

        const notification =
            normalizeNotification(raw);

        if (
            !notification ||
            !belongsToCurrentModule(notification)
        ) {
            return;
        }

        if (state.notifications.has(notification.id)) {
            return;
        }

        notification.is_read = false;

        state.notifications.set(
            notification.id,
            notification
        );

        sortNotifications();
        trimNotifications();

        state.unreadCount += 1;

        renderNotifications();
        updateBadge();
    }

    // -----------------------------------------------------
    // WEBSOCKET
    // -----------------------------------------------------

    function connectWebSocket() {

        if (state.destroyed) {
            return;
        }

        if (!("WebSocket" in window)) {

            console.warn(
                "This browser does not support WebSockets."
            );

            return;
        }

        if (
            state.socket &&
            (
                state.socket.readyState === WebSocket.OPEN ||
                state.socket.readyState === WebSocket.CONNECTING
            )
        ) {
            return;
        }

        const scheme =
            window.location.protocol === "https:"
                ? "wss"
                : "ws";

        const socketUrl =
            `${scheme}://${window.location.host}` +
            CONFIG.websocketPath;

        try {

            state.socket = new WebSocket(socketUrl);

        } catch (error) {

            console.error(
                "Unable to create notification WebSocket:",
                error
            );

            scheduleReconnect();
            return;
        }

        const socket = state.socket;

        socket.onopen = () => {

            if (state.socket !== socket) {
                return;
            }

            state.connected = true;
            state.reconnectAttempt = 0;

            clearReconnectTimer();

            console.info(
                "MediCare HMS: Notification WebSocket connected."
            );
        };

        socket.onmessage = (event) => {

            if (state.socket !== socket) {
                return;
            }

            try {

                const payload = JSON.parse(event.data);

                const notification =
                    payload.notification || payload;

                addLiveNotification(notification);

            } catch (error) {

                console.error(
                    "Invalid notification WebSocket message:",
                    error
                );
            }
        };

        socket.onclose = () => {

            if (state.socket !== socket) {
                return;
            }

            state.connected = false;
            state.socket = null;

            if (!state.destroyed) {
                scheduleReconnect();
            }
        };

        socket.onerror = (error) => {

            console.error(
                "MediCare HMS: Notification WebSocket error:",
                error
            );

            if (
                socket.readyState === WebSocket.OPEN ||
                socket.readyState === WebSocket.CONNECTING
            ) {
                socket.close();
            }
        };
    }

    // -----------------------------------------------------
    // RECONNECTION
    // -----------------------------------------------------

    function scheduleReconnect() {

        if (
            state.destroyed ||
            state.reconnectTimer
        ) {
            return;
        }

        const delay = Math.min(
            CONFIG.reconnectBaseMs *
                (2 ** state.reconnectAttempt),
            CONFIG.reconnectMaxMs
        );

        const jitter = Math.floor(
            Math.random() * CONFIG.reconnectJitterMs
        );

        state.reconnectAttempt += 1;

        state.reconnectTimer = setTimeout(() => {

            state.reconnectTimer = null;
            connectWebSocket();

        }, delay + jitter);
    }

    function clearReconnectTimer() {

        if (state.reconnectTimer) {

            clearTimeout(state.reconnectTimer);
            state.reconnectTimer = null;
        }
    }

    // -----------------------------------------------------
    // PERIODIC REFRESH
    // -----------------------------------------------------

    function startPeriodicRefresh() {

        if (state.refreshTimer) {
            return;
        }

        state.refreshTimer = setInterval(() => {

            if (!document.hidden) {
                loadNotifications();
            }

        }, CONFIG.refreshIntervalMs);
    }

    // -----------------------------------------------------
    // VISIBILITY
    // -----------------------------------------------------

    function handleVisibilityChange() {

        if (document.hidden) {
            return;
        }

        loadNotifications();

        if (
            !state.socket ||
            state.socket.readyState === WebSocket.CLOSED
        ) {
            clearReconnectTimer();
            connectWebSocket();
        }
    }

    // -----------------------------------------------------
    // CLEANUP
    // -----------------------------------------------------

    function cleanup() {

        state.destroyed = true;

        clearReconnectTimer();

        if (state.refreshTimer) {

            clearInterval(state.refreshTimer);
            state.refreshTimer = null;
        }

        if (state.socket) {

            const socket = state.socket;

            state.socket = null;

            socket.onopen = null;
            socket.onmessage = null;
            socket.onclose = null;
            socket.onerror = null;

            if (
                socket.readyState === WebSocket.OPEN ||
                socket.readyState === WebSocket.CONNECTING
            ) {
                socket.close();
            }
        }

        state.connected = false;
    }

})();
