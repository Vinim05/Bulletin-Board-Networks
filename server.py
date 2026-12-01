import socket
import threading
import json
from datetime import datetime 

HOST = "0.0.0.0"
PORT = 5000

clients = {} #maps usernames
public_members = set() #public membership is separate from registration
send_locks = {} #one sending lock per connected socket
messages = [] #stores messages
next_message_id = 1 #gives messages an ID

#groups IDs, members, and messages
groups = { 
    1: { 
        "name": "Group 1",
        "members": set(),
        "messages": []
    },
    2: {
        "name": "Group 2",
        "members": set(),
        "messages": []
    },
    3: {
        "name": "Group 3",
        "members": set(),
        "messages": []
    },
    4: {
        "name": "Group 4",
        "members": set(),
        "messages": []
    },
    5: {
        "name": "Group 5",
        "members": set(),
        "messages": []
    }
}

lock = threading.Lock() #protects shared data

def broadcast(data, exclude=None): #sends data to all clients except the excluded one
    
    with lock: #locks the shared data to prevent concurrent access
        recipients = [
            client_socket #sends data to all clients except the excluded one
            for username, client_socket in clients.items() #gets the socket for each username
            if username in public_members and username != exclude #exclude the sender from the broadcast
        ]
    for client_socket in recipients:
        try:
            send_json(client_socket, data, public=True) #sends the data to the client socket
        except OSError:
            pass #ignores errors if client has disconnected

def group_broadcast(group_id, data, exclude=None): #broadcasts data to all members of a specific group except the excluded one
    with lock: #locks the shared data to prevent concurrent access
        recipients = [ 
            clients[username] #gets the socket for each username in the group
            for username in groups[group_id]["members"] #gets the members of the group
            if username in clients and username != exclude #excludes the sender from the broadcast
        ]
    for client_socket in recipients:
        try: 
            send_json(client_socket, data, group_id=group_id) #sends the data to the client socket
        except OSError:
            pass #ignores errors if client has disconnected

def post_message(username, subject, content): #posts a message to the message board
    global next_message_id #lets function update counter defined outside it

    with lock: #prevents concurrent threads from assigning same message ID
        message = {
            "id": next_message_id, #assigns a unique ID to the message
            "sender": username, #records who sent the message
            "date": datetime.now().isoformat( #records when message was posted
                timespec="seconds"
            ),
            "subject": subject, #records the subject of the message
            "content": content #records the content of the message
        }

        messages.append(message) #stores the entire message
        next_message_id += 1

    broadcast({ #sends a summary to all connected users except sender
        "type": "new_message", #indicates the type of message
        "message": { 
            "id": message["id"], #records the unique ID of the message
            "sender": message["sender"], #records who sent the message
            "date": message["date"], #records the date and time of the message
            "subject": message["subject"] #records the subject of the message
        }
    }, exclude=username)
    return message

def post_group_message(username, group_identifier, subject, content): #posts a message to a specific group
    group_id = find_group(group_identifier) #finds the group ID by its identifier

    if group_id is None: #if the group ID is not found, returns an error message
        return None, "Group not found."

    global next_message_id #global to allow the function to update the message ID counter

    with lock:
        group = groups[group_id] #retrieves the group data using the group ID

        #check if the user belongs in the group
        if username not in group["members"]: 
            return None, "You aren't a member of this group."

        #create message
        message = {
            "id": next_message_id, #assigns a unique ID to the message
            "sender": username, #records who sent the message
            "date": datetime.now().isoformat( #records when message was posted
                timespec="seconds" #records the time with seconds precision
            ),
            "subject": subject, #records the subject of the message
            "content": content #records the content of the message
        }

        #store message privately in group
        group["messages"].append(message)
        next_message_id += 1 #increment the message ID counter

    #notify members of group
    group_broadcast(
        group_id,
        {
            "type": "new_group_message", #indicates the type of message
            "group": group_id, #indicates the group ID where the message was posted
            "message": {
                "id": message["id"], #assigns a unique ID to the message
                "sender": message["sender"], #records who sent the message
                "date": message["date"], #records when message was posted
                "subject": message["subject"] #records the subject of the message
            }
        },
        exclude=username
    )

    return message, None

def get_message(message_id): #gets a message by its ID
    with lock:
        for message in messages: #iterates through all messages
            if message["id"] == message_id: #checks if the message ID matches the requested ID
                return message.copy() #returns a copy of the message to avoid accidental modification
    return None

def get_group_message(username, group_identifier, message_id): #gets a message from a specific group by its ID
    group_id = find_group(group_identifier) 

    if group_id is None: #returns an error if the group ID is not found
        return None, "Grouo not found."

    with lock:
        group = groups[group_id] #retrieves the group data using the group ID

        #only members can get group messages
        if username not in group["members"]: #checks if the user is a member of the group
            return None, "You aren't a member of this group." #returns an error if the user is not a member of the group

        for message in group["messages"]: #iterates through all messages in the group
            if message["id"] == message_id: #checks if the message ID matches the requested ID
                return message.copy(), None #returns a copy of the message to avoid accidental modification

    return None, "Message not found."

def get_users(): #gets the list of all connected users
    with lock:
        return sorted(public_members)

def get_group_users(username, group_identifier): #gets the list of users in a specific group
    group_id = find_group(group_identifier) #retrieves the group ID using the group identifier

    if group_id is None: #returns an error if the group ID is not found
        return None, "group not found." #returns an error if the group is not found

    with lock: #locks the shared data to prevent concurrent access
        group = groups[group_id] #retrieves the group data using the group ID

        if username not in group["members"]: #checks if the user is a member of the group
            return None, "You are not a member of this group" #returns an error if the user is not a member of the group

        return sorted(group["members"]), None

def get_groups(): #gets the list of all groups
    with lock:
        group_list = [] #initializes an empty list to store group information

        for group_id, group in groups.items(): #iterates through all groups and their IDs
            group_list.append({
                "id": group_id, #appends the group ID to the list
                "name": group["name"], #appends the group name to the list
            })

        return group_list

def find_group(group_identifier): #finds a group by its ID or name
    #Accept numeric group ID
    try:
        group_id = int(group_identifier) #converts the group identifier to an integer
        return group_id if group_id in groups else None #returns the group ID if it exists, otherwise returns None

    except(ValueError, TypeError): #catches exceptions if the group identifier is not a valid integer
        pass

    #accept group names
    if isinstance(group_identifier, str): #checks if the group identifier is a string
        for group_id, group in groups.items(): #iterates through all groups and their IDs
            if group["name"].lower() == group_identifier.strip().lower(): #checks if the group name matches the group identifier (case-insensitive)
                return group_id #returns the group ID if a match is found

    return None

def join_group(username, group_identifier): #joins a user to a specific group
    group_id = find_group(group_identifier)

    if group_id is None: #returns an error if the group ID is not found
        return None, "group_not_found"

    with lock: #locks the shared data to prevent concurrent access
        group = groups[group_id]

        if username in group["members"]: #checks if the user is already a member of the group
            return None, "You are already a member" #returns an error if the user is already a member

        #capture existing users and messages
        previous_members = sorted(group["members"])

        recent_messages = [
            {
                "id": msg["id"], #assigns a unique ID to the message
                "sender": msg["sender"], #records who sent the message
                "date": msg["date"], #records when message was posted
                "subject": msg["subject"] #records the subject of the message
            }
            for msg in group["messages"][-2:] #gets the last two messages in the group
        ]

        #register membership
        group["members"].add(username) #adds the user to the group's member list

        #return group info, previous members, and recent messages
        result = {
            "id": group_id, #assigns the group ID to the result
            "name": group["name"], #assigns the group name to the result
            "members": previous_members, #assigns the list of previous members to the result
            "recent_messages": recent_messages #assigns the list of recent messages to the result
        }


    return result, None

def leave_group(username, group_identifier): #removes a user from a specific group
    group_id = find_group(group_identifier)

    if group_id is None: #returns an error if the group ID is not found
        return None, "Group not found" #returns an error if the group ID is not found

    with lock: #locks the shared data to prevent concurrent access
        group = groups[group_id] #retrieves the group data using the group ID

        if username not in group["members"]: #checks if the user is a member of the group
            return None, "You are not a member of this group." #returns an error if the user is not a member of the group

        group["members"].remove(username) #removes the user from the group's member list

    return group_id, None

def join_public(username):
    with lock:
        if username in public_members:
            return None, "You already joined the public board."
        previous_users = sorted(public_members)
        recent_messages = [
            {key: msg[key] for key in ("id", "sender", "date", "subject")}
            for msg in messages[-2:]
        ]
        public_members.add(username)
    return {
        "type": "joined",
        "username": username,
        "users": previous_users,
        "recent_messages": recent_messages
    }, None


def send_json(client_socket, data, public=False, group_id=None):
    message = (json.dumps(data) + "\n").encode("utf-8") #converts dict to JSON string and encodes it to bytes

    with lock: #locks the shared data to prevent concurrent access
        socket_lock = send_locks.get(client_socket) #retrieves the lock for the client socket
    if socket_lock is None: #if the lock is not found, the client has disconnected
        client_socket.sendall(message) #sends the message to the client socket without locking
    else:
        with socket_lock: #locks the client socket to prevent concurrent access
            client_socket.sendall(message) #sends the message to the client socket

def recieve_json(client_file): #receives a JSON message from the client and converts it to a Python dictionary
    line = client_file.readline() #reads a line from the client file

    if not line: #if the line is empty, the client has disconnected
        return None
    try:
        request = json.loads(line)
        return request if request is not None else {}
    except json.JSONDecodeError:
        return {} #handled as an invalid request without closing the connection

def handle_client(client_socket, client_address): #handles communication with a connected client
    client_file = client_socket.makefile("r", encoding="utf-8") #creates a file-like object for reading from the socket
    username = None #initializes the username variable
    with lock:
        send_locks[client_socket] = threading.Lock()

    try: 
        send_json(client_socket, { #sends a message to the client requesting a username
            "type": "username_required" 
        })
        send_json(client_socket, {"type": "group_list", "groups": get_groups()})

        # STEP 1: Register the client
        while username is None: #while the username is not set, keep requesting a username from the client
            request = recieve_json(client_file) #receives a JSON message from the client

            if request is None: #if the request is None, the client has disconnected
                return #disconnects the client

            if not isinstance(request, dict): #if the request is not a dictionary, send an error message to the client
                send_json(client_socket, { 
                    "type": "error",
                    "message": "Invalid request."
                })
                continue

            if request.get("type") == "groups":
                send_json(client_socket, {"type": "group_list", "groups": get_groups()})
                continue

            if request.get("type") != "join": #if the request type is not "join", send an error message to the client
                send_json(client_socket, {
                    "type": "error",
                    "message": "Please provide a username."
                })
                continue

            requested_username = request.get("username") #gets the requested username from the client's request

            if not isinstance(requested_username, str): #if the requested username is not a string, send an error message to the client
                send_json(client_socket, {
                    "type": "error",
                    "request": "join",
                    "message": "Invalid username."
                })
                continue

            requested_username = requested_username.strip() #removes leading and trailing whitespace from the requested username

            if not requested_username: #if the requested username is empty, send an error message to the client
                send_json(client_socket, {
                    "type": "error",
                    "request": "join",
                    "message": "Username cannot be empty."
                })
                continue

            with lock: #locks the shared data to prevent concurrent access
                if requested_username in clients: #checks if the requested username is already taken
                    username_available = False #sets the username_available flag to False
                else: #if the requested username is available, set the username_available flag to True
                    username_available = True

                    previous_users = sorted(public_members) #gets a sorted list of all connected users

                    recent_messages = [ #gets the most recent messages
                        {
                            "id": msg["id"], #assigns a unique ID to the message
                            "sender": msg["sender"], #records who sent the message
                            "date": msg["date"], #records when message was posted
                            "subject": msg["subject"] #records the subject of the message
                        }
                        for msg in messages[-2:] #gets the last two messages in the message list
                    ]

                    clients[requested_username] = client_socket #registers the client socket with the requested username
                    public_members.add(requested_username) #adds the requested username to the set of public members
                    username = requested_username #sets the username variable to the requested username

            if not username_available: #if the requested username is not available, send an error message to the client
                send_json(client_socket, {
                    "type": "error",
                    "request": "join",
                    "message": "Username is already taken."
                })
                continue

            send_json(client_socket, { #sends a confirmation message to the client
                "type": "joined",
                "username": username,
                "users": previous_users,
                "recent_messages": recent_messages
            })

            broadcast({ #broadcasts a message to all connected clients
                "type": "user_joined",
                "username": username
            }, exclude=username)

            print(f"{username} joined from {client_address}")

        #Handle requests from registered clients
        while True: #while the client is connected, keep receiving requests from the client
            request = recieve_json(client_file) #receives a JSON message from the client

            if request is None: #if the request is None, the client has disconnected
                break

            if not isinstance(request, dict): #if the request is not a dictionary, send an error message to the client
                send_json(client_socket, {
                    "type": "error",
                    "message": "Invalid request."
                })
                continue

            request_type = request.get("type") #gets the request type from the client's request


            if request_type == "join": #if the request type is "join", the client wants to join the public message board
                result, error = join_public(username)

                if error: #if there is an error joining the public message board, send an error message to the client
                    send_json(client_socket, {
                        "type": "error",
                        "request": "join",
                        "message": error
                    })
                    continue

                send_json(client_socket, result)

                broadcast({ #broadcasts a message to all connected clients that a new user has joined the public message board
                    "type": "user_joined",
                    "username": username
                }, exclude=username)

            elif request_type == "post": #if the request type is "post", the client wants to post a message to the public message board
                with lock: #locks the shared data to prevent concurrent access
                    is_public_member = username in public_members #checks if the user is a member of the public message board

                if not is_public_member: #if the user is not a member of the public message board, send an error message to the client
                    send_json(client_socket, { #sends an error message to the client
                        "type": "error",
                        "message": "Join the public board first."
                    })
                    continue
                subject = request.get("subject")
                content = request.get("content")

                if not isinstance(subject, str) or not subject.strip(): #if the subject is not a string or is empty, send an error message to the client
                    send_json(client_socket, { #sends an error message to the client
                        "type": "error",
                        "message": "Subject cannot be empty."
                    })
                    continue

                if not isinstance(content, str) or not content.strip(): #if the content is not a string or is empty, send an error message to the client
                    send_json(client_socket, { #sends an error message to the client
                        "type": "error",
                        "message": "Message content cannot be empty."
                    })
                    continue

                message = post_message( #posts the message to the message board
                    username,
                    subject.strip(),
                    content.strip()
                )

                send_json(client_socket, { #sends a confirmation message to the client
                    "type": "message_posted",
                    "message_id": message["id"]
                })

            elif request_type == "groups": #if the request type is "groups", the client wants to get a list of all groups
                send_json(client_socket, {
                    "type": "group_list",
                    "groups": get_groups()
                })

            elif request_type == "groupjoin": #if the request type is "groupjoin", the client wants to join a specific group
                group_identifier = request.get("group")

                result, error = join_group(
                    username, 
                    group_identifier
                )

                if error: #if there is an error joining the group, send an error message to the client
                    send_json(client_socket, {
                        "type": "error",
                        "message": error
                    })
                    continue

                send_json(client_socket, { #sends a confirmation message to the client
                    "type": "group_joined",
                    "group": result["id"],
                    "name": result["name"],
                    "members": result["members"],
                    "recent_messages": result["recent_messages"]  
                    })

                group_broadcast( #broadcasts a message to all members of the group
                    result["id"],
                    {
                        "type": "group_user_joined",
                        "group": result["id"],
                        "username": username
                    },
                    exclude=username
                )

            elif request_type == "grouppost": #if the request type is "grouppost", the client wants to post a message to a specific group
                group_identifier = request.get("group")
                subject = request.get("subject")
                content = request.get("content")

                if not isinstance(subject, str) or not subject.strip(): #if the subject is not a string or is empty, send an error message to the client
                    send_json(client_socket, {
                        "type": "error",
                        "message": "Subject cannot be empty."
                    })
                    continue

                if not isinstance(content, str) or not content.strip(): #if the content is not a string or is empty, send an error message to the client
                    send_json(client_socket, {
                        "type": "error",
                        "message": "Message content cannot be empty."
                    })
                    continue

                message, error = post_group_message( #posts the message to the specific group
                    username,
                    group_identifier,
                    subject.strip(),
                    content.strip()
                )

                if error: #if there is an error posting the message to the group, send an error message to the client
                    send_json(client_socket, { 
                        "type": "error", #sends an error message to the client
                        "message": error #includes the error message
                    })
                    continue

                send_json(client_socket, {
                    "type": "group_message_posted", #sends a confirmation message to the client
                    "group": find_group(group_identifier), #includes the group ID where the message was posted
                    "message_id": message["id"] #includes the unique ID of the posted message
                })

            elif request_type == "groupmessage": #if the request type is "groupmessage", the client wants to get a specific message from a group
                group_identifier = request.get("group")
                message_id = request.get("message_id")

                try: #converts the message ID to an integer
                    message_id = int(message_id)
                except (ValueError, TypeError): #if the message ID is not a valid integer, send an error message to the client
                    send_json(client_socket, {
                        "type": "error",
                        "message": "Invalid message ID."
                    })
                    continue
                message, error = get_group_message( #gets the specific message from the group
                    username, 
                    group_identifier,
                    message_id
                )

                if error: #if there is an error getting the message from the group, send an error message to the client
                    send_json(client_socket, {
                        "type": "error",
                        "message": error
                    })
                    continue

                send_json(client_socket, { #sends the message content to the client
                    "type": "group_message_content",
                    "group": find_group(group_identifier),
                    "message": message
                })

            elif request_type == "users": #if the request type is "users", the client wants to get a list of all connected users
                with lock: #locks the shared data to prevent concurrent access
                    is_public_member = username in public_members #checks if the user is a member of the public message board

                if not is_public_member: #if the user is not a member of the public message board, send an error message to the client
                    send_json(client_socket, {
                        "type": "error",
                        "message": "Join the public board first."
                    })
                    continue

                send_json(client_socket, {
                    "type": "user_list",
                    "users": get_users()
                })

            
            elif request_type == "groupusers": #if the request type is "groupusers", the client wants to get a list of users in a specific group
                group_identifier = request.get("group")

                users, error = get_group_users(
                    username,
                    group_identifier
                )

                if error: #if there is an error getting the list of users in the group, send an error message to the client
                    send_json(client_socket, {
                        "type": "error",
                        "message": error
                    })
                    continue

                send_json(client_socket, { #sends the list of users in the group to the client
                    "type": "group_user_list",
                    "group": find_group(group_identifier),
                    "users": users
                })


            elif request_type == "message": #if the request type is "message", the client wants to get a specific message from the message board
                with lock: #locks the shared data to prevent concurrent access
                    is_public_member = username in public_members #checks if the user is a member of the public message board
                if not is_public_member: #if the user is not a member of the public message board, send an error message to the client
                    send_json(client_socket, {
                        "type": "error",
                        "message": "Join the public board first."
                    })
                    continue
                message_id = request.get("message_id")

                try:
                    message_id = int(message_id) #converts the message ID to an integer
                except (ValueError, TypeError): #if the message ID is not a valid integer, send an error message to the client
                    send_json(client_socket, {
                        "type": "error",
                        "message": "Invalid message ID."
                    })
                    continue

                message = get_message(message_id) #gets the specific message from the message board

                if message is None: #if the message is not found, send an error message to the client
                    send_json(client_socket, {
                        "type": "error",
                        "message": "Message not found."
                    })
                else:
                    send_json(client_socket, { #sends the message content to the client
                        "type": "message_content",
                        "message": message
                    })

            
            elif request_type == "leave":
                with lock:
                    was_public_member = username in public_members
                    public_members.discard(username)

                if not was_public_member:
                    send_json(client_socket, {
                        "type": "error",
                        "request": "leave",
                        "message": "Not a public board member."
                    })
                    continue

                send_json(client_socket, {
                    "type": "left",
                    "message": "Left the public board. Still connected to the server."
                })

                broadcast({
                    "type": "user_left",
                    "username": username
                })


            elif request_type == "groupleave": #if the request type is "groupleave", the client wants to leave a specific group
                group_identifier = request.get("group")

                group_id, error = leave_group( #removes the user from the specific group
                    username,
                    group_identifier
                )

                if error: #if there is an error leaving the group, send an error message to the client
                    send_json(client_socket, {
                        "type": "error", 
                        "message": error
                    })
                    continue

                send_json(client_socket, { #sends a confirmation message to the client
                    "type": "group_left",
                    "group": group_id,
                    "message": "Successfully left the group"
                })

                group_broadcast( #broadcasts a message to all members of the group that the user has left
                    group_id,
                    {
                        "type": "group_user_left",
                        "group": group_id,
                        "username": username
                    }
                )


            else: #if the request type is unknown, send an error message to the client
                send_json(client_socket, {
                    "type": "error",
                    "message": "Unknown request type."
                })

    except (ConnectionError, OSError, json.JSONDecodeError) as error: #catches connection errors, OS errors, and JSON decoding errors
        print(f"Connection error with {client_address}: {error}")

    finally: #cleans up resources and notifies other clients when a client disconnects
        if username is not None:
            with lock:
                clients.pop(username, None) #removes the client from the clients dictionary
                was_public_member = username in public_members
                public_members.discard(username) #removes the user from the public members set


                #remove user from groups
                left_groups = []

                for group_id, group in groups.items(): #iterates through all groups and their IDs
                    if username in group["members"]: #checks if the user is a member of the group
                        group["members"].remove(username)
                        left_groups.append(group_id)


            if was_public_member: #if the user was a member of the public message board, broadcast a message to all connected clients that the user has left
                broadcast({
                    "type": "user_left",
                    "username": username
                })

            for group_id in left_groups: #sends a message to all members of the groups that the user has left
                group_broadcast(
                    group_id,
                    {
                        "type":"group_user_left",
                        "group": group_id,
                        "username": username
                    }
                )

            print(f"{username} disconnected") #prints a message indicating that the user has disconnected

        with lock:
            send_locks.pop(client_socket, None)
        client_file.close()
        client_socket.close()


def start_server(): #starts the server and listens for incoming connections
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # creates a TCP socket, AF_INET = IPv4, 

    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1) #allows the server to reuse the address
    server_socket.bind((HOST, PORT)) #attaches to port 5000
    server_socket.listen() #listens for incoming connections

    print(f"Server is listening on port {PORT}") #prints a message indicating that the server is listening

    while True: #main server loop
        client_socket, client_address = server_socket.accept() #accepts a new connection from a client

        client_thread = threading.Thread( #creates a new thread to handle the client connection
            target=handle_client, #specifies the function to be executed in the thread
            args= (client_socket, client_address) #passes the client socket and address as arguments
        )
        client_thread.start() #starts the thread, allowing it to run concurrently with other threads


if __name__ == "__main__":
    start_server()
