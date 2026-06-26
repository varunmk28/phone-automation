import os

from phone_agent import PhoneAgent
from phone_agent.model import ModelConfig
from phone_agent.agent import AgentConfig

def main():
    model_config = ModelConfig(
        base_url="http://localhost:8000/v1",
        model_name="autoglm-phone-9b-multilingual",
        api_key="EMPTY",
    )
    
    agent_config = AgentConfig(
        max_steps=5,
        lang="en",
        verbose=True,
        device_id=os.environ.get("ADB_DEVICE", "192.168.1.100:5555")
    )
    
    agent = PhoneAgent(model_config=model_config, agent_config=agent_config)
    
    prompt = """
    We are currently on the YouTube thumbnail edit screen.
    1. CRITICAL STEP - THUMBNAIL SELECTION: 
       a. You will see a video timeline/filmstrip at the bottom. The extreme right edge of the video might be dark/black, but you MUST ignore the bright middle frame. 
       b. Tap the ABSOLUTE FAR RIGHT edge of the timeline container, directly against the right boundary of the screen.
       c. DO NOT click 'Done' or the checkmark yet!
    2. ONLY AFTER you have tapped the right edge of the timeline, tap the checkmark button (top right) to confirm.
    """
    
    print("Testing thumbnail selection...")
    result = agent.run(prompt)
    print("Result:", result)

if __name__ == "__main__":
    main()
