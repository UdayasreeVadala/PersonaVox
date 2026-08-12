from caspian_sdk import CommClient
client = CommClient()  # reads CASPIAN_API_KEY from your .env automatically
result = client.connect_instagram()
print(result)