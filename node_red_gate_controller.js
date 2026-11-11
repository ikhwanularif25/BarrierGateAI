const STORE = "file";
const BASELINE_KEY = "smartgate_last_validate";
const COMMAND_TOPIC = "metindo/smartgate/RM_GATE_01/command";
const EMPTY_WAIT_MS = 1000;
const CLEAR_WAIT_MS = 3000;
const CAMERA_MAX_GAP_MS = 3000;
const ODOO_MAX_AGE_MS = 30000;
const now = Date.now();

let s = context.get("gateSession") || {
    opened: false, aiClass: null, aiAt: 0,
    emptySince: null, clearSince: null, presenceAt: null
};

function finish(reason, command) {
    context.set("gateSession", s);
    const monitor = {
        payload: {
            reason, command: command || null,
            openedByController: s.opened, aiClass: s.aiClass,
            checkedAt: new Date(now).toISOString()
        }
    };
    node.status({
        fill: command === "OPEN" ? "green" : command === "CLOSE" ? "blue" : "yellow",
        shape: "dot", text: command ? command + " | " + reason : reason
    });
    const commandMsg = command
        ? {topic: COMMAND_TOPIC, payload: command, qos: "0", retain: false}
        : null;
    return [commandMsg, monitor];
}

try {
    if (msg.gateEvent === "presence") {
        const p = msg.payload;
        if (!p || typeof p.has_vehicle !== "boolean") {
            return finish("Laporan presence tidak valid");
        }
        const previousPresenceAt = s.presenceAt;
        s.presenceAt = now;
        if (p.has_vehicle) {
            s.clearSince = null;
        } else {
            s.aiClass = null;
            s.aiAt = 0;
            s.emptySince = null;
            if (!s.opened) {
                s.clearSince = null;
                return finish("Area kosong | tidak ada sesi OPEN");
            }
            if (s.clearSince === null || previousPresenceAt === null ||
                now - previousPresenceAt > CAMERA_MAX_GAP_MS) {
                s.clearSince = now;
            }
            if (now - s.clearSince >= CLEAR_WAIT_MS) {
                s.opened = false;
                s.clearSince = null;
                s.presenceAt = null;
                return finish("Tidak ada kendaraan selama 3 detik", "CLOSE");
            }
            return finish("Menunggu area kosong selama 3 detik");
        }
    } else if (msg.barrier_detection) {
        const p = msg.barrier_detection;
        const allowed = ["forklift_loaded", "forklift_empty", "troli_loaded", "troli_empty"];
        if (!allowed.includes(p.class_name) || p.inside_roi !== true ||
            typeof p.confidence !== "number" || !Number.isFinite(p.confidence) ||
            p.confidence < 0 || p.confidence > 1) {
            return finish("Deteksi tidak valid");
        }
        const previousClass = s.aiClass;
        const previousAiAt = s.aiAt;
        s.aiClass = p.class_name;
        s.aiAt = now;
        s.clearSince = null;

        if (p.class_name.endsWith("_empty")) {
            // Both EMPTY classes describe an unloaded vehicle. A class-name
            // fluctuation alone must not restart the five-second EMPTY timer.
            const wasEmpty = typeof previousClass === "string" && previousClass.endsWith("_empty");
            if (s.emptySince === null || !wasEmpty || now - previousAiAt > CAMERA_MAX_GAP_MS) {
                s.emptySince = now;
            }
        } else {
            s.emptySince = null;
        }
    } else if (msg.gateEvent !== "odoo_update") {
        return finish("Event tidak dikenali");
    }

    if (s.opened) {
        return finish("Sesi OPEN aktif | menunggu kendaraan lewat");
    }
    const aiFresh = s.aiClass !== null && now - s.aiAt <= CAMERA_MAX_GAP_MS;
    if (!aiFresh) {
        s.emptySince = null;
        return finish("Menunggu deteksi AI terbaru");
    }
    if (s.aiClass.endsWith("_empty")) {
        if (s.emptySince !== null && now - s.emptySince >= EMPTY_WAIT_MS) {
            s.opened = true;
            s.clearSince = null;
            return finish("EMPTY terdeteksi selama 5 detik", "OPEN");
        }
        return finish("EMPTY | menunggu 5 detik");
    }

    const live = flow.get("smartgate_odoo_live");
    if (!live || !live.data || now - live.receivedAt > ODOO_MAX_AGE_MS) {
        return finish("LOADED | menunggu query Odoo terbaru");
    }
    const stored = flow.get(BASELINE_KEY, STORE);
    if (!stored || !stored.data) {
        return finish("LOADED | baseline belum tersedia");
    }
    const current = live.data;
    const baseline = stored.data;
    const same = String(baseline.picking_id) === String(current.picking_id) &&
                 baseline.reference === current.reference;
    if (same) {
        return finish("LOADED | belum ada validasi baru");
    }
    flow.set(BASELINE_KEY, {
        data: {...current}, savedAt: new Date(now).toISOString(), reason: "loaded_open_command"
    }, STORE);
    s.opened = true;
    s.clearSince = null;
    return finish("LOADED + validasi baru " + current.reference, "OPEN");
} catch (err) {
    node.error(err.message, msg);
    return finish("Error controller | tidak mengirim command");
}
