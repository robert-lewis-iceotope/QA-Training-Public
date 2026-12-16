# ShowScout 2 – How the App Works

A map of every part of the app and how they connect. GitHub draws the diagram below automatically.

- **Solid arrows** show code calling other code.
- **Dotted arrows** show supporting links: settings, the cache, browser assets and the tests.
- **Colours** follow the layers: teal = user, blue = app shell, purple = pages, orange = logic and data, green = outside APIs, grey = quality checks.

```mermaid
flowchart TB
    %% ===== Layer 1: User =====
    subgraph USER["👤 User"]
        direction LR
        browser["<b>Web browser</b><br/>The user's screen; stores watchlist,<br/>history and theme locally"]
        appjs["<b>assets/app.js</b><br/>Keyboard shortcuts, live<br/>countdowns, episode filter"]
        css["<b>assets/styles.css</b><br/>Look and feel;<br/>dark and light themes"]
    end

    %% ===== Layer 2: App shell =====
    subgraph SHELL["🧱 App shell"]
        direction LR
        app["<b>app.py</b><br/>Starts the Dash web server"]
        layout["<b>layout.py</b><br/>Page frame: top bar,<br/>menu, footer"]
        callbacks["<b>callbacks.py</b><br/>Traffic controller: reads the URL,<br/>handles clicks, searches, exports"]
    end

    %% ===== Layer 3: Pages and UI =====
    subgraph PAGES["📄 Pages and UI"]
        subgraph VIEWS["views/"]
            direction LR
            home["<b>home.py</b><br/>Discover page and<br/>today's spotlight"]
            search["<b>search.py</b><br/>Search results"]
            show["<b>show.py</b><br/>Show page: overview,<br/>episodes, cast, gallery"]
            watchcard["<b>watch_card.py</b><br/>Where-to-watch card"]
            person["<b>person.py</b><br/>Actor page and filmography"]
            tonight["<b>tonight.py</b><br/>TV guide by country and day"]
            watchlist["<b>watchlist.py</b><br/>Saved shows and next episodes"]
            compare["<b>compare.py</b><br/>Two shows head to head"]
            charts["<b>rankings.py</b><br/>The charts page: ranked shows by mood, genre<br/>and region; Surprise me"]
        end
        components["<b>components.py</b><br/>Reusable building blocks:<br/>cards, badges, buttons"]
        chartspy["<b>charts.py</b><br/>Ratings graphs and heatmaps"]
    end

    %% ===== Layer 4: Logic and data =====
    subgraph LOGIC["⚙️ Logic and data"]
        direction LR
        services["<b>services.py</b><br/>Pure helpers: dates, stats,<br/>binge maths, CSV/ICS exports"]
        client["<b>client.py</b><br/>Talks to TVmaze;<br/>rate limit and retries"]
        watch["<b>watch.py</b><br/>Talks to TMDB for UK streaming<br/>services; fails safely"]
        cache["<b>cache.py</b><br/>Short-term memory so repeat<br/>requests are instant"]
        catalogue["<b>catalogue.py</b><br/>Builds the charts from TVmaze's<br/>full index; saved in .cache/"]
        config["<b>config.py + .env</b><br/>Settings and secret API token<br/>(kept off GitHub)"]
    end

    %% ===== Layer 5: Outside world =====
    subgraph EXTERNAL["🌐 Outside world"]
        direction LR
        tvmaze(["<b>TVmaze API</b><br/>Show, episode, cast<br/>and schedule data"])
        tmdb(["<b>TMDB API (JustWatch)</b><br/>Where to watch in the UK"])
    end

    %% ===== Quality checks =====
    subgraph QA["✅ Quality checks"]
        direction TB
        tests["<b>tests/</b><br/>110 automated tests;<br/>no internet needed"]
        testpy["<b>test.py</b><br/>QA checklist run"]
        sharepoint[("<b>SharePoint results folder</b><br/>Dated test report")]
        flow{{"<b>Power Automate flow</b><br/>Picks up the report"}}
        testpy -->|"writes report"| sharepoint
        sharepoint -->|"triggers"| flow
    end

    %% ===== Connections =====
    browser <-->|"page requests and updates"| app
    appjs -.-> browser
    css -.-> browser
    app --> layout
    app --> callbacks
    callbacks -->|"builds the page"| VIEWS
    VIEWS -->|"uses building blocks"| components
    VIEWS --> chartspy
    charts -->|"ranks shows from"| catalogue
    catalogue -->|"reads the show index"| client
    VIEWS -->|"formats and calculates"| services
    callbacks --> services
    VIEWS -->|"asks for show data"| client
    callbacks --> client
    show -->|"asks where to watch"| watchcard
    watchcard --> watch
    client -.->|"checks memory first"| cache
    watch -.->|"checks memory first"| cache
    client -->|"HTTPS"| tvmaze
    watch -->|"HTTPS"| tmdb
    config -.->|"settings and token"| client
    config -.-> watch
    testpy --> client
    tests -.->|"checks"| LOGIC

    %% ===== Styling =====
    classDef user fill:#0f766e,stroke:#5eead4,color:#fff
    classDef shell fill:#1e40af,stroke:#93c5fd,color:#fff
    classDef page fill:#6b21a8,stroke:#d8b4fe,color:#fff
    classDef logic fill:#c2410c,stroke:#fdba74,color:#fff
    classDef ext fill:#15803d,stroke:#86efac,color:#fff
    classDef qa fill:#475569,stroke:#cbd5e1,color:#fff

    class browser,appjs,css user
    class app,layout,callbacks shell
    class home,search,show,watchcard,person,tonight,watchlist,compare,charts,components,chartspy page
    class services,client,watch,cache,catalogue,config logic
    class tvmaze,tmdb ext
    class tests,testpy,sharepoint,flow qa
```

See [README.md](README.md) for setup, features and how to run the tests.
