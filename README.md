# News -> Facebook Auto Poster (free)

Apni news publish korle (10 minute er moddhe) robot nijei:
1. News er title + chobi niye "Strip Style" photo card banay
2. Apnar 3-4 ta Facebook page e card post kore (caption = shudhu news title)
3. Post er comment e news er link dey
4. Prottek page e 5/6 ta card post er por ekta link-share kore (caption e link thake na, shudhu preview card)

## Setup
1. config.yaml e: site_url, feed_url (WordPress hole https://apnar-site.com/feed), page_id gulo, rong, logo.
2. assets/logo.png e apnar logo rakhun (optional).
3. Facebook Page Access Token (protita page er) — permission: pages_manage_posts, pages_manage_engagement, pages_read_engagement, pages_show_list
4. GitHub repo (PUBLIC repo hole minute limit nai, secrets safe thake) -> Settings > Secrets > Actions:
   FB_TOKEN_1, FB_TOKEN_2, FB_TOKEN_3 (FB_TOKEN_4)
5. Actions tab -> "News to Facebook" -> Run workflow -> test_card tick -> card ta download kore dekhun
6. Card thik thakle test_card ta tick chhara chalan. Er por auto.

Prothom real run e purono news post hoy na, shudhu "dekha" mark hoy. Er por thekei notun news post hobe.
