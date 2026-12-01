Names: Vinesh Murikinati, Andrew Brauer

**Instructions:**
Run server.py in one terminal, and client.py in another on 2 devices on the same network. Then test the functionality below.

**For Part 1:**
a %connect command followed by the address and port number of a running bulletin board server to connect to.
– a %join command to join the single message board
– a %post command followed by the message subject and the message content or main body to post a
message to the board.
– a %users command to retrieve a list of users in the same group.
– a %leave command to leave the group.
– a %message command followed by message ID to retrieve the content of the message.
– an %exit command to disconnect from the server and exit the client program.

**For Part 2:**
– a %groups command to retrieve a list of all groups that can be joined.
– a %groupjoin command followed by the group id/name to join a specific group.
– a %grouppost command followed by the group id/name, the message subject, and the message content or main body to post a message to a message board owned by a specific group.
– a %groupusers command followed by the group id/name to retrieve a list of users in the given group.
– a %groupleave command followed by the group id/name to leave a specific group.
– a %groupmessage command followed by the group id/name and message ID to retrieve the content of the message posted earlier on a message board owned by a specific group.

**Major Problem:**

We ran into an issue where, when a user joined the server, only one recent message was displayed instead of the required two. To overcome this issue, we had to look closely at our code and identify what was causing the error by reviewing the recent message logic. We found that the indexing was off by one due to a missing colon, which we then fixed, giving us the desired result of displaying two recent messages.

Another major issue we ran into was that the %leave command was disconnecting the client from the server entirely instead of just removing the user from the message board, doing the function of %exit as well. After looking through the code, we found that leaving the message board was causing the server to close the TCP connection. To overcome this issue, we had to separate the logic for leaving the message board from the logic for disconnecting from the server by creating a separate %exit command.
