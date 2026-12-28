# Put the page online with AWS

Optional: the project runs on your own computer without any of this. There are two ways:
on your own server (EC2), or as a Lightsail container. **Both can cost money from the
moment they exist until you delete them**, even when nobody visits. Check the prices first.

## What is different online
- The page asks for a password (any user name works). The server refuses to start for
  other computers without one of at least 12 characters.
- Every browser gets its own world. After 50, the one unused for longest is removed.
- Live AI is off unless you give the server an `ANTHROPIC_API_KEY`. Visitors then spend
  your money, so all of them together get 300 AI questions (a job asks about 5). After
  that the page uses offline rules and says so. A restart begins a new 300. Set
  `TRUSTNET_AI_LIMIT` to change it, and set a spending limit in the Claude Console too.
- Worlds are kept in memory: a restart or a new version starts everyone again.

Run exactly **one** container (scale 1). Two would not share their worlds.

# A. On your own server (EC2)

1. You need a Linux server with Git, Docker and the Compose plugin (`docker compose
   version` must work), about 1 GB of memory, and a fixed (Elastic) IP address.
2. In its security group, open ports **80** and **443** to everyone, and 22 only to
   your own address. Port 8000 stays closed.
3. On the server:

       git clone https://github.com/sahithichowdaryB/Dumroo-building.git
       cd Dumroo-building
       nano .env

4. Put two lines in `.env`. Without a domain of your own, write the server's public IP
   with dashes, followed by `.sslip.io` (a free service that points the name at that IP):

       SITE=203-0-113-10.sslip.io
       TRUSTNET_PASSWORD=your-long-password

   Use only letters, numbers and dashes in the password, at least 12 characters.
   For live AI, add a third line: `ANTHROPIC_API_KEY=your-key`.
5. Start it, then open `https://` followed by your SITE name:

       docker compose up -d --build

HTTPS is needed: over plain http the browser drops the visitor cookie and the password
is not encrypted. If the page does not open, look at `docker compose logs caddy`.
Update with `git pull` and the command from step 5. Stop with `docker compose down`.
To end the cost, terminate the server and release its IP address in AWS.

# B. As a Lightsail container

## 1. Try the container on your own computer
Needs Docker. Choose your own password.

    docker build -t trustnet .
    docker run --rm -p 127.0.0.1:8000:8000 -e TRUSTNET_PASSWORD="your-long-password" trustnet

Open http://localhost:8000 in Chrome or Firefox.

## 2. Prepare AWS
1. Create an AWS account with billing.
2. Install the AWS CLI and the Lightsail plugin. On macOS:
   `brew install awscli aws/tap/lightsailctl`
3. Sign in with `aws login` or `aws configure`. Never put AWS keys in this folder.

## 3. Create the service and send the container
Frankfurt is used here; choose another region if you like.

    export AWS_REGION=eu-central-1
    aws lightsail create-container-service --service-name trustnet --power micro --scale 1
    docker build --platform linux/amd64 -t trustnet:aws .
    aws lightsail push-container-image --service-name trustnet --label web --image trustnet:aws

The last command prints an image name such as `:trustnet.web.1`. Wait until this says
`READY`:

    aws lightsail get-container-services --service-name trustnet --query "containerServices[0].state"

## 4. Start it
In the Lightsail console open **Containers > trustnet > Deployments > Create deployment**:

| Setting | Value |
|---|---|
| Container name | `web` |
| Image | the name from step 3, with the colon |
| Environment variable `TRUSTNET_PASSWORD` | your long password |
| Environment variable `TRUSTNET_ALLOWED_HOSTS` | `*.cs.amazonlightsail.com` |
| Open port | `8000`, HTTP |
| Public endpoint | `web`, health check path `/health` |

When the deployment is active, open the public domain shown on that page. Give judges
the address and the password privately, not in this repository.

## 5. Remove it, which also ends the cost

    aws lightsail delete-container-service --service-name trustnet
