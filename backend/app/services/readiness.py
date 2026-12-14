"""Read-only checks for the entrance-and-checkout presentation."""

import time


async def showcase_readiness(rt, expected_cameras=3, require_led=False):
    checks = []

    def check(key, label, ok, detail, *, required=True):
        checks.append(dict(id=key, label=label, ok=bool(ok), detail=detail, required=required))

    def result():
        return dict(
            ready=all(c["ok"] for c in checks if c["required"]),
            mode=rt.config.mode,
            expected_cameras=expected_cameras,
            checked_at=time.time(),
            checks=checks,
        )

    try:
        rt.store.one("SELECT 1")
    except Exception:
        check("database", "База даних", False, "База недоступна. Перевірте диск і перезапустіть сервер.")
        return result()
    check("database", "База даних", True, "З’єднання працює.")
    tasks = rt.tasks + list(rt.lane_tasks.values())
    check(
        "tasks", "Фонові задачі", bool(rt.tasks) and all(not t.done() for t in tasks),
        "Планувальник, моніторинг і запущені пости мають працювати без зупинок.",
    )
    simulated = rt.config.mode == "demo"
    check(
        "vision", "Розпізнавання та перевірка живості",
        simulated or (rt.vision.ready and rt.vision.liveness.status()["available"]),
        "Симуляція: справжні обличчя не перевіряються." if simulated else
        "Потрібні завантажені YuNet, SFace та обидві моделі MiniFASNet. "
        "Перевірте: python scripts/install_models.py --liveness --check",
    )
    configured = rt.store.all("SELECT * FROM cameras WHERE enabled=1")
    workers = rt.cameras.workers
    now = time.monotonic()

    def fresh(row):
        worker = workers.get(row["id"])
        frame = worker.buffer.latest() if worker else None
        return bool(
            worker and worker.status == "ONLINE" and frame and now - frame.timestamp < 2.5
            and (simulated or row["source_type"] in ("usb", "rtsp", "http"))
        )

    online = [row for row in configured if fresh(row)]
    failed = [row["name"] for row in configured if row not in online]
    check(
        "cameras", "Камери стенда",
        len(online) >= expected_cameras and not failed,
        f"Свіже відео: {len(online)} / {len(configured)}, потрібно щонайменше {expected_cameras}. "
        + ("Перевірте Iriun і призначення USB: " + ", ".join(failed) if failed else
           "Для каси використовуйте окремий телефон."),
    )
    points = {p["id"] for p in rt.store.all(
        "SELECT id FROM access_points WHERE enabled=1 AND deleted_at IS NULL"
    )}
    entrances = [c for c in online if c["access_point_id"] in points and not c["checkout"]]
    active_points = {c["access_point_id"] for c in entrances}
    check(
        "entrances", "Пости доступу", bool(entrances) and (
            simulated or all(c["id"] in rt.gates for c in entrances)
        ),
        "Призначте камери активним терміналам. Для автоматичного розпізнавання "
        "запустіть scripts/run_camera.py без --lane і залиште віртуальні замки.",
    )
    check(
        "checkout", "Окрема камера каси",
        any(c["checkout"] and c["access_point_id"] is None for c in online),
        "У розділі «Камери» призначте один окремий USB-пристрій на «Каса».",
    )
    try:
        if simulated:
            candidates = rt.store.all(
                """SELECT u.id FROM users u JOIN biometric_templates b ON b.user_id=u.id
                WHERE u.active=1 AND u.role_id='member' AND b.model='demo-synthetic-v1'
                AND EXISTS(SELECT 1 FROM consent_records c WHERE c.user_id=u.id AND c.revoked_at IS NULL)"""
            )
            access_people = [r["id"] for r in candidates]
        else:
            refreshed = await rt.gallery.refresh()
            access_people = [r[0] for r in rt.gallery.people] if refreshed else []
        refreshed = await rt.payment_gallery.refresh()
        payment_people = [r[0] for r in rt.payment_gallery.people] if refreshed else []
        permitted = any(
            rt.access.decide(member, point, True)[0]
            for member in access_people for point in active_points
        )
        funded = any(
            (rt.store.one(
                "SELECT balance FROM wallet_entries WHERE user_id=? ORDER BY seq DESC LIMIT 1", (member,)
            ) or {}).get("balance", 0) >= 3550
            for member in payment_people
        )
        check(
            "enrollment", "Учасник для проходу", permitted,
            "Зареєструйте обличчя зі згодою та надайте доступ хоча б до одного підключеного поста.",
        )
        check(
            "balance", "Учасник для покупки 35,50 ₴", funded,
            "Потрібен активний профіль із сумісним обличчям, згодою на оплату та балансом від 35,50 ₴.",
        )
    except Exception:
        check(
            "enrollment", "Шаблони учасників", False,
            "Не вдалося прочитати шаблони. Перевірте ключ шифрування та повторіть реєстрацію в цій базі.",
        )
    led = rt.led.status() if rt.led else None
    check(
        "led", "Контролер індикації", led is not None and led["connected"],
        "Плату не підключено. Екран, журнал і касу можна репетирувати без неї." if not led else
        "Перевірте COM-порт, прошивку індикаторів і USB-кабель. Плата має відповідати BPASS-LED/1.",
        required=require_led or led is not None,
    )
    return result()
