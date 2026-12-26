import os
import re
import base64
import zlib

# আপনার প্রজেক্টের সব ফাইলের লিস্ট
PROTECTED_FILES = [
    "SHAKIB_NovaCore.py",
    "SHAKIB_CipherByte.py",
    "SHAKIB_AetherLogin.py",
    "main.py",
    "SHAKIB_RemoveFriendSchema.py",
    "SHAKIB_ThunderSchema.py",
    "SHAKIB_CosmicCodec.py",
    "SHAKIB_HeaderForge.py",
    "SHAKIB_PulseEngine.py",
    "SHAKIB_HistoryPacket.py",
    "SHAKIB_DeviceGenerator.py",
    "SHAKIB_DeviceCount.py",
    "SHAKIB_FriendObject.py",
    "SHAKIB_WhisperPacket.py",
    "SHAKIB_FriendResult.py",
    "SHAKIB_JoinFlowManager.py",
    "SHAKIB_KyroTitle.py",
    "SHAKIB_LoginRequest.py",
    "SHAKIB_LoginResponse.py",
    "SHAKIB_PortSchema.py",
    "SHAKIB_RoomJoin.py",
    "SHAKIB_SquadJoinSchema.py",
    "SHAKIB_RequestSchema.py",
    "SHAKIB_QueueSchema.py",
    "SHAKIB_TeamMessage.py",
]

def process_file(filepath):
    if not os.path.exists(filepath):
        print(f"[-] File not found: {filepath}")
        return

    try:
        # ১. ফাইল রিড করা
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()

        # ২. এনক্রিপ্টেড স্ট্রিং খোঁজা
        match = re.search(r"_b64\.b85decode\('([^']+)'\)", content)
        if not match:
            print(f"[-] No encrypted code found in {filepath}")
            return

        enc_str = match.group(1)

        # ৩. ডিক্রিপ্ট করা
        decrypted_bytes = zlib.decompress(base64.b85decode(enc_str))
        decrypted_code = decrypted_bytes.decode("utf-8")

        # ৪. ব্যাকআপ রাখা (নিরাপত্তার জন্য)
        with open(filepath + ".bak", "w", encoding="utf-8") as f:
            f.write(content)

        # ৫. পুরনো এনক্রিপ্টেড কোড ডিলিট করে নতুন ডিক্রিপ্টেড কোড পেস্ট করা
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(decrypted_code)

        print(f"[+] Successfully Decrypted & Replaced: {filepath}")

    except Exception as e:
        print(f"[!] Error processing {filepath}: {e}")

if __name__ == "__main__":
    print("Starting Auto-Decrypt Process...\n")
    for file in PROTECTED_FILES:
        process_file(file)
    
    print("\n✅ All files processed successfully!")
    print("Original files are backed up as '.bak' files if you need to revert.")