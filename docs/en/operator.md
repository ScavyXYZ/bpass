[bpass](../../README.en.md) · [Українська](../uk/operator.md)

# Operator guide

[Setup](setup.md) · [Board](http://127.0.0.1:8001/console/?tab=board) · [Troubleshooting](operations.md)

## Before the session

1. Explain what will be stored, who can see the board and when records will be removed. Offer a non-biometric alternative. Keep bystanders out of view.
2. Start the phone clients. Windows exposes Iriun and DroidCam sources as webcams. In **Камери → Додати камеру** (Cameras → Add camera), select USB and check the preview. Cover each lens in turn to identify its feed.
3. In **Термінали → Змінити** (Terminals → Edit), assign a camera to the entrance. Check direction, enabled status and the virtual lock. Multiple cameras on one entrance share its indicator pair.
4. Detach the checkout camera from any terminal. In **Камери → Змінити** (Cameras → Edit), select **Камера каси** (Checkout camera). Verify the checkout feed.
5. In **Користувачі** (Users), create an active member with a unique identifier. Grant only the required entrances. Check the schedule and expiry.

## Enroll a face

Choose **Додати обличчя** (Add face), select a camera and confirm the participant’s consent. Keep one entire face in the frame with light from the front. Select **Зареєструвати** (Enroll).

- **Simplified stand.** Look straight ahead until three samples are accepted. The operator must personally confirm that the participant is present.
- **Strict mode.** Follow the prompts to face forward, turn slightly and return to center. Only enrollment requires this gesture.

Wait for confirmation. Enrollment updates the profile template without unlocking a door. If entry fails, check permissions, consent and camera assignment before enrolling again.

## Rehearsal and acceptance checks

Use **Перевірка стенда** (Readiness) to check models and feeds. Monitor decisions and events on **Стенд** (Board). Compare the actual LEDs with the displayed states.

| Scenario | Expected evidence |
|---|---|
| Authorized participant | Correct entrance turns green, one passage event, photo in the log when captured |
| Participant stays in view | No duplicate entry. Leave the frame for at least a second and wait for relocking before retrying |
| Missing permission | Lock remains closed. Check the display for the reason. An unusable frame may produce no event |
| Consented photo test | No entry or charge. Stop the automated demonstration if a photo is accepted |
| Camera unavailable | No new grant at that station. Check the other stations independently |

## Test purchase

1. Obtain separate face-payment consent and enable it in the profile. An administrator credits the test balance. For this example start with UAH 100.00.
2. Open **Каса** (Checkout), select the camera, enter UAH 35.50 and start one check. The participant looks forward. Verify the identity and receipt. The expected balance is UAH 64.50.
3. Try charging UAH 70.00. With insufficient funds the balance should remain UAH 64.50. Inspect the ledger. Neither operation should open a door.
4. After an interruption, reconcile the ledger before retrying. A new operation ID could cause another debit.

## End of session

Sign out, stop the server with Ctrl+C, close camera clients and follow the agreed data deletion plan. Closing a browser does not stop background recognition.
