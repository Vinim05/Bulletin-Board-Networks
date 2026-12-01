import socket
import threading
import json
import shlex

HOST = "127.0.0.1" #default server address for local connections
PORT = 5000


def connect_to_server(host, port):
    client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM) #creates an IPv4 TCP socket

    try:
        client_socket.connect((host, port))
        print("Connected to server!")
        return client_socket
    except OSError as error:
        print("Could not connect to server:", error)
        client_socket.close()
        return None


def send_request(client_socket, request):
    message = json.dumps(request) + "\n" #converts dict to JSON with one request per line
    client_socket.sendall(message.encode("utf-8"))


def close_connection(client_socket):
    try:
        client_socket.shutdown(socket.SHUT_RDWR) #stops sending and receiving so the receiver can exit
    except OSError:
        pass #ignores errors if the connection has already closed
    client_socket.close()


def display_message(message):
    print("Message ID:", message.get("id"))
    print("Sender:", message.get("sender"))
    print("Post Date:", message.get("date"))
    print("Subject:", message.get("subject"))
    if "content" in message: #summaries do not include the full message content
        print("Content:", message["content"])
    print()


def display_response(response): #displays server replies and board notifications
    response_type = response.get("type")

    if response_type == "username_required":
        print("Type %join to choose a username and join the public board.")

    elif response_type == "joined":
        #show existing users and recent public messages after joining
        print("Joined the public board as", response.get("username"))
        users = response.get("users", [])
        print("Users already on the board:", ", ".join(users) if users else "None")
        recent_messages = response.get("recent_messages", [])
        print("Last two messages:")
        if not recent_messages:
            print("No previous messages.")
        for message in recent_messages:
            display_message(message)

    elif response_type == "user_joined":
        print(response.get("username"), "joined the public board.")

    elif response_type == "user_left":
        print(response.get("username"), "left the public board.")

    elif response_type == "new_message":
        print("New message posted:")
        display_message(response.get("message", {}))

    elif response_type == "message_posted":
        print("Message posted! Message ID:", response.get("message_id"))

    elif response_type == "user_list":
        users = response.get("users", [])
        print("Users in public board:")
        for username in users:
            print("-", username)

    elif response_type == "message_content":
        display_message(response.get("message", {}))

    elif response_type == "left":
        print(response.get("message", "Left the public board."))

    elif response_type == "group_list":
        print("Available private groups:")
        for group in response.get("groups", []):
            print(f"- {group['id']}: {group['name']}")

    elif response_type == "group_joined":
        #show existing members and recent messages for this group
        print(f"Joined {response.get('name')} (ID: {response.get('group')}).")