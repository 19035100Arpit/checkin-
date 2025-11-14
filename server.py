#!/usr/bin/env python3
"""
Navitaire Booking Retrieval HTTP Server

An HTTP API server that retrieves booking information from the Navitaire API.
This server exposes REST endpoints to fetch booking data using authorization
tokens and saves the response to PNR.json.
"""

import asyncio
import json
import logging
from typing import Any, Dict

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import uvicorn

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger("navitaire-booking-server")

# Create FastAPI app
app = FastAPI(
    title="Navitaire Booking Retrieval API",
    description="HTTP API server for retrieving booking information from Navitaire API",
    version="1.0.0"
)

# Request models
class BookingRequest(BaseModel):
    record_locator: str
    last_name: str

class TokenResponse(BaseModel):
    success: bool
    token: str = None
    error: str = None

class BookingResponse(BaseModel):
    success: bool
    message: str = None
    record_locator: str = None
    booking_data: Dict[str, Any] = None
    error: str = None

def save_to_file(data: Dict[str, Any], filename: str = "PNR.json") -> None:
    """
    Save JSON data to a file.
    
    Args:
        data: The data to save as JSON
        filename: The filename to save to (default: PNR.json)
    
    Raises:
        IOError: If file cannot be written
    """
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        logger.info(f"Successfully saved booking data to {filename}")
    except Exception as e:
        logger.error(f"Failed to save data to {filename}: {str(e)}")
        raise IOError(f"Could not save data to file: {str(e)}")

def generate_authorization_token(
    base_url: str = "https://dotrezapi.test.6e.navitaire.com"
) -> str:
    """
    Generate an authorization token from the Navitaire API.
    
    The API accepts an empty JSON body {} to generate a token.
    
    Args:
        base_url: Base URL for the Navitaire API
    
    Returns:
        String containing the authorization token
    
    Raises:
        requests.RequestException: If token generation fails
        ValueError: If response cannot be parsed as JSON
    """
    # Construct the token endpoint
    endpoint = f"{base_url}/api/v1/token"
    
    # Prepare headers
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "MCP-Navitaire-Server/1.0.0"
    }
    
    # Prepare request body - empty JSON as per API specification
    payload = {}
    
    logger.info(f"Requesting authorization token from {endpoint}")
    
    try:
        # Make the POST request for token
        response = requests.post(
            endpoint,
            headers=headers,
            json=payload,
            timeout=30
        )
        
        # Log the response status
        logger.info(f"Token API response status: {response.status_code}")
        
        # Accept both 200 and 201 status codes for token generation
        if response.status_code not in [200, 201]:
            response.raise_for_status()
        
        # Log raw response for debugging
        logger.info(f"Raw token API response: {response.text}")
        
        # Parse JSON response
        try:
            token_data = response.json()
            
            # Log the complete response structure for debugging
            logger.info(f"Token API response structure: {list(token_data.keys())}")
            logger.info(f"Token API response data: {token_data}")
            
            # Extract token from response - Navitaire API structure is {"data": {"token": "..."}}
            token = None
            
            # First check for the specific Navitaire structure
            if 'data' in token_data and isinstance(token_data['data'], dict) and 'token' in token_data['data']:
                token = token_data['data']['token']
                logger.info("Found token in data.token field (Navitaire structure)")
            else:
                # Fallback to other possible field names
                possible_fields = [
                    'token', 'access_token', 'authToken', 'bearer_token', 'accessToken',
                    'jwt', 'jwtToken', 'auth_token', 'authorization_token', 'bearerToken',
                    'sessionToken', 'apiToken', 'securityToken', 'authenticationToken'
                ]
                
                for field in possible_fields:
                    if field in token_data:
                        token = token_data[field]
                        logger.info(f"Found token in field: {field}")
                        break
                
                # If still no token found, try to extract from nested objects
                if not token:
                    for key, value in token_data.items():
                        if isinstance(value, dict):
                            for nested_field in possible_fields:
                                if nested_field in value:
                                    token = value[nested_field]
                                    logger.info(f"Found token in nested field: {key}.{nested_field}")
                                    break
                            if token:
                                break
            
            # If still no token, check if the entire response is the token (string response)
            if not token and isinstance(token_data, str):
                token = token_data
                logger.info("Response is a string token")
            
            if not token:
                # If no token found, log the complete response for debugging
                logger.error(f"Token not found in response. Complete response: {json.dumps(token_data, indent=2)}")
                raise ValueError("Authorization token not found in API response")
            
            logger.info("Successfully generated authorization token")
            return token
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON token response: {str(e)}")
            raise ValueError(f"Invalid JSON response from token API: {str(e)}")
            
    except requests.exceptions.Timeout:
        logger.error("Token API request timed out")
        raise requests.RequestException("Request to token API timed out")
    except requests.exceptions.ConnectionError:
        logger.error("Failed to connect to token API")
        raise requests.RequestException("Could not connect to token API")
    except requests.exceptions.HTTPError as e:
        # Log the response body for debugging
        try:
            error_body = response.text
            logger.error(f"Token API HTTP {response.status_code} response body: {error_body}")
        except:
            pass
            
        if response.status_code == 401:
            logger.error("Unauthorized token generation request")
            raise requests.RequestException("Unauthorized access to token API")
        elif response.status_code == 400:
            logger.error("Bad request to token API")
            raise requests.RequestException(f"Bad request to token API (400): {error_body if 'error_body' in locals() else str(e)}")
        else:
            logger.error(f"Token API HTTP error {response.status_code}: {str(e)}")
            raise requests.RequestException(f"Token API request failed: {str(e)}")
    except Exception as e:
        logger.error(f"Unexpected error during token generation: {str(e)}")
        raise requests.RequestException(f"Unexpected token generation error: {str(e)}")

def retrieve_booking_from_api(
    authorization_token: str, 
    record_locator: str, 
    last_name: str,
    base_url: str = "https://dotrezapi.test.6e.navitaire.com"
) -> Dict[str, Any]:
    """
    Retrieve booking information from the Navitaire API using an authorization token.
    
    Args:
        authorization_token: Bearer token for API authentication
        record_locator: The booking record locator/PNR
        last_name: Last name associated with the booking
        base_url: Base URL for the Navitaire API
    
    Returns:
        Dict containing the API response
    
    Raises:
        requests.RequestException: If API request fails
        ValueError: If response cannot be parsed as JSON
    """
    # Construct the API endpoint
    endpoint = f"{base_url}/api/nsk/v2/booking/retrieve"
    
    # Prepare headers
    headers = {
        "Authorization": f"Bearer {authorization_token}",
        "Content-Type": "application/json",
        "User-Agent": "MCP-Navitaire-Server/1.0.0"
    }
    
    # Prepare query parameters - try different parameter names based on Navitaire API
    params = {
        "recordLocator": record_locator,  # Try camelCase
        "lastName": last_name             # Try camelCase
    }
    
    logger.info(f"Making API request to {endpoint} for record locator: {record_locator}")
    
    try:
        # Make the GET request
        response = requests.get(
            endpoint,
            headers=headers,
            params=params,
            timeout=30  # 30 second timeout
        )
        
        # Log the response status
        logger.info(f"API response status: {response.status_code}")
        
        # Raise an exception for bad status codes
        response.raise_for_status()
        
        # Parse JSON response
        try:
            booking_data = response.json()
            logger.info("Successfully retrieved and parsed booking data")
            return booking_data
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {str(e)}")
            raise ValueError(f"Invalid JSON response from API: {str(e)}")
            
    except requests.exceptions.Timeout:
        logger.error("API request timed out")
        raise requests.RequestException("Request to Navitaire API timed out")
    except requests.exceptions.ConnectionError:
        logger.error("Failed to connect to Navitaire API")
        raise requests.RequestException("Could not connect to Navitaire API")
    except requests.exceptions.HTTPError as e:
        # Log the response body for debugging
        try:
            error_body = response.text
            logger.error(f"HTTP {response.status_code} response body: {error_body}")
        except:
            pass
            
        if response.status_code == 401:
            logger.error("Invalid authorization token")
            raise requests.RequestException("Invalid authorization token")
        elif response.status_code == 404:
            logger.error("Booking not found")
            raise requests.RequestException("Booking not found with provided record locator and last name")
        elif response.status_code == 400:
            logger.error("Bad request - check parameter format")
            raise requests.RequestException(f"Bad request (400): {error_body if 'error_body' in locals() else str(e)}")
        else:
            logger.error(f"HTTP error {response.status_code}: {str(e)}")
            raise requests.RequestException(f"API request failed: {str(e)}")
    except Exception as e:
        logger.error(f"Unexpected error during API request: {str(e)}")
        raise requests.RequestException(f"Unexpected error: {str(e)}")

@app.post("/api/booking/retrieve", response_model=BookingResponse)
async def retrieve_booking(request: BookingRequest) -> BookingResponse:
    """
    Retrieve booking information from Navitaire API and save to PNR.json.
    
    This endpoint first generates an authorization token (no credentials required),
    then fetches booking details using that token. The response is saved to PNR.json file.
    
    Args:
        request: BookingRequest containing record_locator and last_name
    
    Returns:
        BookingResponse containing the booking information retrieved from the API
    
    Raises:
        HTTPException: If required parameters are missing or API calls fail
    """
    record_locator = request.record_locator
    last_name = request.last_name
    # Validate inputs
    if not record_locator or not record_locator.strip():
        raise HTTPException(status_code=400, detail="record_locator is required and cannot be empty")
    
    if not last_name or not last_name.strip():
        raise HTTPException(status_code=400, detail="last_name is required and cannot be empty")
    
    # Clean the inputs
    record_locator = record_locator.strip().upper()
    last_name = last_name.strip()
    
    logger.info(f"Retrieving booking for record locator: {record_locator}, last name: {last_name}")
    
    try:
        # Step 1: Generate authorization token (no credentials needed)
        logger.info("Step 1: Generating authorization token...")
        authorization_token = generate_authorization_token()
        logger.info("Authorization token generated successfully")
        
        # Step 2: Retrieve booking from API using the token
        logger.info("Step 2: Retrieving booking data...")
        booking_data = retrieve_booking_from_api(
            authorization_token=authorization_token,
            record_locator=record_locator,
            last_name=last_name
        )
        
        # Save to file
        save_to_file(booking_data)
        
        # Return the booking data
        logger.info("Successfully completed booking retrieval")
        return BookingResponse(
            success=True,
            message="Booking retrieved successfully and saved to PNR.json",
            record_locator=record_locator,
            booking_data=booking_data
        )
        
    except (requests.RequestException, IOError) as e:
        # Log the error and return error response
        error_message = str(e)
        logger.error(f"Booking retrieval failed: {error_message}")
        
        return BookingResponse(
            success=False,
            error=error_message,
            record_locator=record_locator
        )
    except Exception as e:
        # Catch any unexpected errors
        error_message = f"Unexpected error during booking retrieval: {str(e)}"
        logger.error(error_message)
        
        return BookingResponse(
            success=False,
            error=error_message,
            record_locator=record_locator
        )

@app.get("/api/booking/retrieve/{record_locator}/{last_name}", response_model=BookingResponse)
async def retrieve_booking_get(record_locator: str, last_name: str) -> BookingResponse:
    """
    Retrieve booking information via GET request (alternative to POST).
    
    Args:
        record_locator: The booking record locator/PNR (6-character alphanumeric)
        last_name: Last name of the passenger as it appears on the booking
    
    Returns:
        BookingResponse containing the booking information
    """
    # Create request object and call the main function
    request = BookingRequest(record_locator=record_locator, last_name=last_name)
    return await retrieve_booking(request)

@app.get("/")
async def root():
    """Root endpoint providing API information."""
    return {
        "message": "Navitaire Booking Retrieval API",
        "version": "1.0.0",
        "endpoints": {
            "/api/booking/retrieve": "POST - Retrieve booking information",
            "/api/token/generate": "GET - Generate authorization token",
            "/health": "GET - Health check",
            "/docs": "GET - API documentation"
        }
    }

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "navitaire-booking-api"}

@app.get("/api/token/generate", response_model=TokenResponse)
async def generate_token():
    """Generate an authorization token for API access."""
    try:
        token = generate_authorization_token()
        logger.info("Authorization token generated via HTTP endpoint")
        return TokenResponse(success=True, token=token)
    except Exception as e:
        error_message = str(e)
        logger.error(f"Token generation failed: {error_message}")
        return TokenResponse(success=False, error=error_message)

def main():
    """Main entry point for the HTTP server."""
    logger.info("Starting Navitaire Booking Retrieval HTTP Server")
    
    # Configuration
    host = "0.0.0.0"  # Listen on all interfaces
    port = 8000       # Default port
    
    logger.info(f"Server will be available at: http://localhost:{port}")
    logger.info(f"API documentation at: http://localhost:{port}/docs")
    
    try:
        # Run the server using uvicorn
        uvicorn.run(
            app,
            host=host,
            port=port,
            log_level="info",
            access_log=True
        )
    except KeyboardInterrupt:
        logger.info("Server stopped by user")
    except Exception as e:
        logger.error(f"Server error: {str(e)}")
        raise

if __name__ == "__main__":
    main()