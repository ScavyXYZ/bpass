#include <Arduino.h>
#include <ArduinoJson.h>
#include <ESP32Servo.h>
#include <mbedtls/md.h>
#include <esp_system.h>
#include "secrets.h"

// A desktop servo model only. A real installation needs independently certified egress.
constexpr int SERVO_PIN=18, LED_PIN=2, BUZZER_PIN=19, SENSOR_PIN=23;
Servo door;
String bootId, input, lastCommand;
uint32_t lastSequence=0, closeAt=0;
bool unlocked=false;

String mac(const String& payload) {
  unsigned char digest[32];
  const auto* md=mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
  mbedtls_md_hmac(md, reinterpret_cast<const unsigned char*>(FACEPASS_HARDWARE_KEY), strlen(FACEPASS_HARDWARE_KEY), reinterpret_cast<const unsigned char*>(payload.c_str()), payload.length(), digest);
  char hex[65];
  for(int i=0;i<32;i++) snprintf(hex+i*2,3,"%02x",digest[i]);
  return String(hex);
}

bool constantEqual(const String& a,const String& b) {
  if(a.length()!=64 || b.length()!=64) return false;
  uint8_t mismatch=0;
  for(int i=0;i<64;i++) mismatch |= a[i]^b[i];
  return mismatch==0;
}

void reply(bool ok,const String& id) {
  JsonDocument value;value["ok"]=ok;value["id"]=id;value["boot"]=bootId;
  value["sequence"]=lastSequence;value["sensor"]=digitalRead(SENSOR_PIN)==LOW?"CLOSED":"OPEN";
  value["state"]=unlocked?"UNLOCKED":"LOCKED";
  String payload;serializeJson(value,payload);
  JsonDocument envelope;envelope["payload"]=payload;envelope["mac"]=mac(payload);
  serializeJson(envelope,Serial);Serial.println();
}

void handle(const String& message) {
  JsonDocument envelope;
  if(deserializeJson(envelope,message)) return;
  String payload=envelope["payload"]|"", signature=envelope["mac"]|"";
  if(!constantEqual(mac(payload),signature)) return;
  if(payload.startsWith("HELLO|")) {reply(true,payload.substring(6));return;}
  // OPEN|boot_nonce|monotonic_sequence|command_uuid|duration_ms
  String fields[5];int start=0;
  for(int i=0;i<4;i++){int end=payload.indexOf('|',start);if(end<0)return;fields[i]=payload.substring(start,end);start=end+1;}
  fields[4]=payload.substring(start);
  if(fields[0]!="OPEN" || fields[1]!=bootId || fields[3].length()!=36) return;
  char* seqEnd=nullptr;char* durationEnd=nullptr;
  unsigned long sequence=strtoul(fields[2].c_str(),&seqEnd,10);
  unsigned long duration=strtoul(fields[4].c_str(),&durationEnd,10);
  if(*seqEnd || *durationEnd || !sequence || duration<1000 || duration>10000) return;
  if(sequence==lastSequence && fields[3]==lastCommand) {reply(true,lastCommand);return;}
  if(sequence<=lastSequence) {reply(false,fields[3]);return;}
  lastSequence=sequence;lastCommand=fields[3];
  door.write(90);digitalWrite(LED_PIN,HIGH);digitalWrite(BUZZER_PIN,HIGH);
  unlocked=true;closeAt=millis()+duration;
  reply(true,lastCommand);
}

void setup() {
  Serial.begin(115200);input.reserve(1024);
  pinMode(LED_PIN,OUTPUT);pinMode(BUZZER_PIN,OUTPUT);pinMode(SENSOR_PIN,INPUT_PULLUP);
  door.attach(SERVO_PIN);door.write(0);
  char nonce[33];for(int i=0;i<4;i++)snprintf(nonce+i*8,9,"%08lx",static_cast<unsigned long>(esp_random()));bootId=nonce;
  if(strlen(FACEPASS_HARDWARE_KEY)<32 || String(FACEPASS_HARDWARE_KEY).startsWith("REPLACE")){while(true)delay(1000);}
}

void loop() {
  while(Serial.available()){
    char c=Serial.read();
    if(c=='\n'){handle(input);input="";}
    else if(input.length()<1024)input+=c;
    else {input="";while(Serial.available())Serial.read();}
  }
  if(unlocked && static_cast<int32_t>(millis()-closeAt)>=0){door.write(0);digitalWrite(LED_PIN,LOW);unlocked=false;}
  digitalWrite(BUZZER_PIN,unlocked && static_cast<int32_t>(closeAt-millis())>2800?HIGH:LOW);
  delay(1);
}
