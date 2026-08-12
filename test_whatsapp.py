from caspian_sdk import CommClient

client = CommClient()
result = client.start_whatsapp_onboarding(display_name="Gatekeeper")
print(result)