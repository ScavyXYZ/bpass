#pragma once
// Copy to secrets.h. Provision a fresh shared random ASCII key of >=32 bytes.
// Never commit secrets.h. The Python adapter must receive the exact same bytes.
#define FACEPASS_HARDWARE_KEY "REPLACE_WITH_A_RANDOM_KEY_AT_LEAST_32_BYTES"
