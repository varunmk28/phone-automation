import os
import random
from phone_agent import PhoneAgent
from phone_agent.model import ModelConfig
from phone_agent.agent import AgentConfig

# Titles and descriptions pool
TITLES = [
    "Amazing video uploaded by AI",
    "Automating YouTube with AutoGLM",
    "Testing Phone Automation",
    "Daily Auto Upload"
]
DESCRIPTIONS = [
    "This video was uploaded entirely by an AI agent on my Android phone.",
    "Testing out the new phone agent framework.",
    "Another automated upload."
]

def main():
    title = random.choice(TITLES)
    desc = random.choice(DESCRIPTIONS)
    
    # Configure model to point to our local server
    model_config = ModelConfig(
        base_url="http://localhost:8000/v1",
        model_name="autoglm-phone-9b-multilingual",
        api_key="EMPTY",
    )
    
    # Create Agent
    agent_config = AgentConfig(
        max_steps=100,
        lang="en",
        verbose=True,
        device_id=os.environ.get("ADB_DEVICE", "192.168.1.100:5555")
    )
    agent = PhoneAgent(model_config=model_config, agent_config=agent_config)
    
    # Execute task
    tags = "AI, Automation, Technology, AutoGLM"
    prompt = f"""
    1. STRICT INSTRUCTION: Open the app literally named 'YouTube'. Look for the red YouTube icon. DO NOT open "抖音" or "TikTok".
    2. Click the '+' or 'Upload' button at the bottom center to upload a video.
    3. Select the most recent video from the gallery.
    4. CRITICAL STEP - THUMBNAIL SELECTION: 
       a. Click the thumbnail edit button (usually a pencil icon on the video preview).
       b. When the thumbnail edit screen opens, you will see a video timeline/filmstrip at the bottom. You MUST tap the extreme right edge of this timeline to select the final frame. DO NOT click 'Done' yet!
       c. ONLY AFTER you have tapped the right edge of the timeline, tap the 'Done' or checkmark button (top right or bottom right) to confirm.
    5. Enter the title: '{title}'.
    6. Add the description: '{desc}'.
    7. Add the tags: '{tags}'.
    8. Tap 'Upload' or 'Next' to complete the upload.
    """
    
    print("Starting YouTube automation task...")
    result = agent.run(prompt)
    print("Task Result:", result)
    
    # Cleanup: Delete the video to keep the gallery clean
    print("Cleaning up video from phone...")
    os.system("adb shell rm /sdcard/DCIM/Camera/test.mp4")
    os.system("adb shell am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///sdcard/DCIM/Camera/test.mp4")

if __name__ == "__main__":
    main()
