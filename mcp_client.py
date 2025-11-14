#!/usr/bin/env python3
"""
Simple MCP client that demonstrates the retrieve_booking tool via MCP protocol.
This uses the mcp package to properly communicate with the FastMCP server.
"""

import asyncio
import json
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    """Main function to test MCP booking retrieval."""
    
    print("🚀 MCP Booking Retrieval Test")
    print("=" * 40)
    
    # Your booking credentials
    authorization_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJVbmtub3duIiwianRpIjoiZTBjNjIzNzMtY2JhOS03NGJkLTU2YTQtZTE5ZjNiZTZiMGQ3IiwiaXNzIjoiZG90UkVaIEFQSSJ9.oPqutwXbE2wbSRvJ5Q2Amo1UdPc4TRrgsa300hGCSOU"
    record_locator = "V15Z8A"
    last_name = "Kumar"
    
    print(f"📋 Record Locator: {record_locator}")
    print(f"👤 Last Name: {last_name}")
    print(f"🔑 Token: {authorization_token[:20]}...")
    print("=" * 40)
    
    try:
        # Server parameters for stdio communication
        server_params = StdioServerParameters(
            command="python",
            args=["server.py"]
        )
        
        print("🔗 Connecting to MCP server...")
        
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                # Initialize the session
                print("🤝 Initializing MCP session...")
                await session.initialize()
                
                # List available tools
                print("📋 Listing available tools...")
                tools = await session.list_tools()
                
                tool_names = [tool.name for tool in tools.tools]
                print(f"🔧 Available tools: {tool_names}")
                
                # Find the retrieve_booking tool
                retrieve_tool = next((tool for tool in tools.tools if tool.name == 'retrieve_booking'), None)
                
                if not retrieve_tool:
                    print("❌ retrieve_booking tool not found!")
                    return
                
                print(f"✅ Found tool: {retrieve_tool.name}")
                print(f"📝 Description: {retrieve_tool.description}")
                
                # Call the retrieve_booking tool
                print("\n🎯 Calling retrieve_booking tool via MCP...")
                
                result = await session.call_tool(
                    "retrieve_booking",
                    {
                        "authorization_token": authorization_token,
                        "record_locator": record_locator,
                        "last_name": last_name
                    }
                )
                
                print("\n🎊 MCP TOOL CALL SUCCESSFUL!")
                print("=" * 40)
                
                # Display results
                if result.content:
                    for item in result.content:
                        if hasattr(item, 'text'):
                            # Parse the JSON response if it's a text item
                            try:
                                response_data = json.loads(item.text)
                                if response_data.get('success'):
                                    print(f"✅ Success: {response_data.get('message')}")
                                    print(f"📋 Record Locator: {response_data.get('record_locator')}")
                                    
                                    # Show booking summary
                                    booking_data = response_data.get('booking_data', {})
                                    breakdown = booking_data.get('breakdown', {})
                                    if breakdown:
                                        print(f"💰 Total Amount: ₹{breakdown.get('totalAmount', 'N/A')}")
                                    
                                    # Show flight info
                                    journeys = booking_data.get('journeys', [])
                                    if journeys and journeys[0].get('segments'):
                                        segment = journeys[0]['segments'][0]
                                        print(f"✈️  Flight: {segment.get('identifier', 'N/A')}")
                                        print(f"🛫 Route: {segment.get('designator', {}).get('departure')} → {segment.get('designator', {}).get('arrival')}")
                                    
                                else:
                                    print(f"❌ Error: {response_data.get('error')}")
                            except json.JSONDecodeError:
                                print(f"📄 Response: {item.text}")
                        else:
                            print(f"📄 Content: {item}")
                
                print(f"\n💾 Check PNR.json for complete booking data")
                print("🎯 MCP protocol communication successful!")
                
    except Exception as e:
        print(f"💥 Error during MCP communication: {str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())