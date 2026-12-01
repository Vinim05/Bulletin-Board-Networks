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
        members = response.get("members", [])
        print("Members already in the group:", ", ".join(members) if members else "None")
        print("Last two group messages:")
        recent_messages = response.get("recent_messages", [])
        if not recent_messages:
            print("No previous messages.")
        for message in recent_messages:
            display_message(message)

    elif response_type in ("group_user_joined", "group_user_left"):
        action = "joined" if response_type == "group_user_joined" else "left"
        print(f"{response.get('username')} {action} Group {response.get('group')}.")

    elif response_type == "new_group_message":
        print(f"New message in Group {response.get('group')}:")
        display_message(response.get("message", {}))

    elif response_type == "group_message_posted":
        print(f"Message posted to Group {response.get('group')}! Message ID: {response.get('message_id')}")

    elif response_type == "group_user_list":
        print(f"Members of Group {response.get('group')}:")
        for username in response.get("users", []):
            print("-", username)

    elif response_type == "group_message_content":
        print(f"Message from Group {response.get('group')}:")
        display_message(response.get("message", {}))

    elif response_type == "group_left":
        print(f"Left Group {response.get('group')}. Still connected to the server.")

    elif response_type == "error":
        print("Error:", response.get("message", "Unknown error"))

    else:
        print("Server response:", response)


def receive_messages(client_socket, joined, join_reply, disconnected, registered):
    try:
        #read one JSON response per line while the main thread handles input
        with client_socket.makefile("r", encoding="utf-8") as stream:
            for line in stream:
                response = json.loads(line)
                if not isinstance(response, dict):
                    print("Invalid server response.")
                    continue

                response_type = response.get("type")
                #update membership only after the server confirms the change
                if response_type == "joined":
                    registered.set()
                    joined.set()
                elif response_type == "left":
                    joined.clear()

                display_response(response)

                if response_type in ("joined", "left") or (
                    response_type == "error" and response.get("request") in ("join", "leave")
                ):
                    join_reply.set() #lets the waiting command continue after displaying the reply
    except (OSError, ValueError) as error:
        print("Connection error:", error)
    finally:
        #clear connection state and release any command waiting for a reply
        joined.clear()
        registered.clear()
        disconnected.set()
        join_reply.set()
        client_socket.close()
        print("Disconnected from server.")


def handle_command(client_socket, command, joined, join_reply, disconnected, registered):
    if command == "%join":
        if joined.is_set():
            print("You already joined the public board.")
            return

        request = {"type": "join"}
        if not registered.is_set(): #rejoining uses the username already registered on this connection
            username = input("Enter username: ").strip()
            if not username:
                print("Username cannot be empty.")
                return
            request["username"] = username

        join_reply.clear() #clear the previous reply before sending a new request
        send_request(client_socket, request)
        if not join_reply.wait(timeout=10):
            #close the connection if membership cannot be confirmed
            print("No response from server. Closing connection.")
            close_connection(client_socket)
        return

    if command == "%groups":
        send_request(client_socket, {"type": "groups"})
        return

    try:
        parts = shlex.split(command) #keeps quoted group names together
    except ValueError:
        print("Invalid command: check your quotation marks.")
        return
    if not parts:
        return
    group_commands = ("%groupjoin", "%grouppost", "%groupusers", "%groupleave", "%groupmessage")
    if parts[0] in group_commands:
        #private group commands require a registered username
        if not registered.is_set():
            print("Choose a username first using %join.")
            return
        request_type = parts[0][1:] #removes the % prefix to match the server request type
        arguments = parts[1:]
        request = {"type": request_type}
        if request_type == "groupmessage":
            if len(arguments) >= 2:
                #the last argument is the message ID; earlier words identify the group
                group = " ".join(arguments[:-1])
                message_id = arguments[-1]
            elif not arguments:
                group = input("Group ID or name: ").strip()
                message_id = input("Message ID: ").strip()
            else:
                print("Usage: %groupmessage <group> <message_id>")
                return
            try:
                #message IDs must be positive integers
                message_id = int(message_id)
                if message_id <= 0:
                    raise ValueError
            except ValueError:
                print("Invalid message ID.")
                return
            request["message_id"] = message_id
        else:
            group = " ".join(arguments) if arguments else input("Group ID or name: ").strip()
        if not group:
            print("Group cannot be empty.")
            return
        request["group"] = group
        if request_type == "grouppost":
            request["subject"] = input("Subject: ").strip()
            request["content"] = input("Message: ").strip()
        send_request(client_socket, request)
        return

    if parts[0] not in ("%post", "%users", "%message", "%leave"):
        print("Invalid command.")
        return
    if not joined.is_set(): #public commands require current public board membership
        print("Join the public board first using %join.")
        return

    if command == "%post":
        subject = input("Subject: ").strip()
        content = input("Message: ").strip()
        send_request(client_socket, {
            "type": "post",
            "subject": subject,
            "content": content
        })

    elif command == "%users":
        send_request(client_socket, {"type": "users"})

    elif command == "%message" or command.startswith("%message "):
        #accept a message ID in the command or ask for it separately
        parts = command.split()
        if len(parts) == 2:
            message_id = parts[1]
        elif len(parts) == 1:
            message_id = input("Message ID: ").strip()
        else:
            print("Usage: %message <message_id>")
            return

        try:
            message_id = int(message_id)
            if message_id <= 0:
                raise ValueError
        except ValueError:
            print("Invalid message ID.")
            return

        send_request(client_socket, {
            "type": "message",
            "message_id": int(message_id)
        })

    elif command == "%leave":
        #wait for confirmation before accepting another membership command
        join_reply.clear()
        send_request(client_socket, {"type": "leave"})
        if not join_reply.wait(timeout=10):
            print("No response from server. Closing connection.")
            close_connection(client_socket)

    else:
        print("Invalid command.")

def main():
    client_socket = None
    receiver = None
    disconnected = threading.Event() #tracks whether the connection has closed
    disconnected.set()
    joined = threading.Event() #tracks public board membership
    join_reply = threading.Event() #signals a reply to a join or leave request
    registered = threading.Event() #tracks username registration separately from public membership

    print("Welcome to the Bulletin Board!")
    print("Use %connect or %connect <host> <port> to connect.")
    print("Public: %join, %post, %users, %message <id>, %leave")
    print("Private: %groups, %groupjoin <group>, %grouppost <group>,")
    print("         %groupusers <group>, %groupleave <group>, %groupmessage <group> <id>")
    print("Use %exit to disconnect and close the client.")

    while True:
        try:
            command = input("> ").strip()

            if command == "%exit":
                break

            elif command == "%connect" or command.startswith("%connect "):
                if client_socket is not None and not disconnected.is_set():
                    print("Already connected.")
                    continue

                parts = command.split()
                if len(parts) == 1:
                    host, port = HOST, PORT #uses defaults when no server address is provided
                elif len(parts) == 3:
                    host = parts[1]
                    try:
                        port = int(parts[2])
                        if not 1 <= port <= 65535:
                            raise ValueError
                    except ValueError:
                        print("Invalid port number.")
                        continue
                else:
                    print("Usage: %connect <host> <port>")
                    continue

                if client_socket is not None:
                    close_connection(client_socket)

                client_socket = connect_to_server(host, port)
                if client_socket is None:
                    continue

                #create fresh state for each successful connection
                disconnected = threading.Event()
                joined = threading.Event()
                join_reply = threading.Event()
                registered = threading.Event()

                #receive replies in the background while the user enters commands
                receiver = threading.Thread(
                    target=receive_messages,
                    args=(client_socket, joined, join_reply, disconnected, registered),
                    daemon=True
                )
                receiver.start()

            elif client_socket is None or disconnected.is_set():
                print("Not connected. Use %connect to reconnect.")

            else:
                handle_command(client_socket, command, joined, join_reply, disconnected, registered)

        except OSError as error:
            print("Connection error:", error)
            if client_socket is not None:
                close_connection(client_socket)
            client_socket = None

        except (EOFError, KeyboardInterrupt):
            print("\nClosing client.")
            break

#close the socket and give the receiver time to finish
    if client_socket is not None:
        close_connection(client_socket)
    if receiver is not None:
        receiver.join(timeout=2)

        
if __name__ == "__main__":
    main()