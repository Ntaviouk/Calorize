*** Settings ***
Documentation     Browser/context setup, `data-testid` helpers, gestures and the API helpers that create test data.
...               Every test creates its own user through the API and deletes it again in the teardown.
Library           Browser
Library           RequestsLibrary
Library           Collections
Library           String
Library           OperatingSystem
Library           ../libraries/TestData.py
Variables         ../variables/config.py

*** Variables ***
${DOWNLOADS}      ${OUTPUT DIR}${/}downloads

*** Keywords ***
# ---------------------------------------------------------------- browser
Open Mobile Browser
    [Documentation]    One Chromium per suite. A fake camera feeds the scanner; nothing needs real hardware.
    New Browser    chromium    headless=${HEADLESS}
    ...    args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"]
    Set Retry Assertions For    6s
    Set Browser Timeout    15s

Open Mobile Context
    [Documentation]    iPhone-like context: 390x844, touch, mobile UA, uk-UA locale, Europe/Kyiv time zone.
    New Context    viewport=${VIEWPORT}    userAgent=${USER_AGENT}    hasTouch=${True}    isMobile=${True}
    ...    deviceScaleFactor=3    locale=${LOCALE}    timezoneId=${TIMEZONE}    acceptDownloads=${True}
    ...    serviceWorkers=block    permissions=["camera"]

Open Desktop Context
    [Documentation]    1440x900 mouse-driven context (no touch, no mobile UA) for the lg+ desktop layout.
    New Context    viewport={"width": 1440, "height": 900}    locale=${LOCALE}    timezoneId=${TIMEZONE}
    ...    acceptDownloads=${True}    serviceWorkers=block

Open App
    [Arguments]    ${path}=/
    New Page    ${BASE_URL}${path}
    Wait For Load State    networkidle    timeout=15s

Close Browser Context
    Run Keyword And Ignore Error    Close Context    CURRENT

# ---------------------------------------------------------------- test ids
Tid
    [Arguments]    ${id}
    RETURN    css=[data-testid="${id}"]

Click Tid
    [Arguments]    ${id}
    Click    ${{ 'css=[data-testid="' + $id + '"]' }}

Fill Tid
    [Arguments]    ${id}    ${text}
    Fill Text    ${{ 'css=[data-testid="' + $id + '"]' }}    ${text}

Text Of Tid
    [Arguments]    ${id}
    ${text}=    Get Text    ${{ 'css=[data-testid="' + $id + '"]' }}
    RETURN    ${text}

Tid Should Be Visible
    [Arguments]    ${id}    ${timeout}=10s
    Wait For Elements State    ${{ 'css=[data-testid="' + $id + '"]' }}    visible    timeout=${timeout}

Tid Should Be Gone
    [Arguments]    ${id}    ${timeout}=10s
    Wait For Elements State    ${{ 'css=[data-testid="' + $id + '"]' }}    detached    timeout=${timeout}

Tid Text Should Be
    [Arguments]    ${id}    ${expected}
    Get Text    ${{ 'css=[data-testid="' + $id + '"]' }}    ==    ${expected}

Tid Text Should Contain
    [Arguments]    ${id}    ${expected}
    Get Text    ${{ 'css=[data-testid="' + $id + '"]' }}    *=    ${expected}

Count Of Tid Should Be
    [Arguments]    ${id}    ${count}
    Get Element Count    ${{ 'css=[data-testid="' + $id + '"]' }}    ==    ${count}

# ---------------------------------------------------------------- page-level assertions
Path Should Be
    [Arguments]    ${path}
    Wait Until Keyword Succeeds    8s    200ms    Url Path Equals    ${path}

Url Path Equals
    [Arguments]    ${path}
    ${url}=    Get Url
    ${actual}=    Evaluate    __import__('urllib.parse').parse.urlparse($url).path
    Should Be Equal    ${actual}    ${path}

Body Scroll Should Be Unlocked
    [Documentation]    The shared overlay scroll lock must always release `document.body.style.overflow`.
    Wait Until Keyword Succeeds    5s    200ms    Body Overflow Should Be Empty

Body Overflow Should Be Empty
    ${overflow}=    Evaluate JavaScript    ${None}    () => document.body.style.overflow
    Should Be Equal    ${overflow}    ${EMPTY}

Diary Should Be Open
    Tid Should Be Visible    week-strip    15s

Body Overflow Should Be Hidden
    ${overflow}=    Evaluate JavaScript    ${None}    () => document.body.style.overflow
    Should Be Equal    ${overflow}    hidden

Toast Should Be Shown
    [Arguments]    ${kind}=ok
    Wait For Elements State    css=[data-testid="toast"][data-kind="${kind}"]    visible    timeout=8s

# ---------------------------------------------------------------- gestures
Swipe Horizontally
    [Documentation]    Real touch events (touchstart, touchmove, touchend) dispatched on the element.
    [Arguments]    ${selector}    ${from_x}    ${to_x}
    ${args}=    Create Dictionary    x1=${from_x}    x2=${to_x}
    Evaluate JavaScript    ${selector}
    ...    (el, a) => { const mk = (type, x) => { const t = new Touch({identifier: 1, target: el, clientX: x, clientY: 200}); const end = type === 'touchend'; return new TouchEvent(type, {bubbles: true, cancelable: true, touches: end ? [] : [t], targetTouches: end ? [] : [t], changedTouches: [t]}); }; el.dispatchEvent(mk('touchstart', a.x1)); el.dispatchEvent(mk('touchmove', (a.x1 + a.x2) / 2)); el.dispatchEvent(mk('touchend', a.x2)); }
    ...    arg=${args}

Pull Down With Touch
    [Documentation]    A finger pulls the scrollable body of a sheet down by `distance` px (sheet must be scrolled to the top).
    [Arguments]    ${selector}    ${distance}=260
    ${args}=    Create Dictionary    distance=${distance}
    Evaluate JavaScript    ${selector}
    ...    (el, a) => { const y0 = 300; const mk = (type, y) => { const t = new Touch({identifier: 1, target: el, clientX: 150, clientY: y}); const end = type === 'touchend'; return new TouchEvent(type, {bubbles: true, cancelable: true, touches: end ? [] : [t], targetTouches: end ? [] : [t], changedTouches: [t]}); }; el.scrollTop = 0; el.dispatchEvent(mk('touchstart', y0)); for (let i = 1; i <= 8; i++) el.dispatchEvent(mk('touchmove', y0 + (a.distance * i) / 8)); el.dispatchEvent(mk('touchend', y0 + a.distance)); }
    ...    arg=${args}

Drag Down With Pointer
    [Documentation]    Press on the grabber at the top of the element and drag down (sheet handles use pointer events; buttons in
    ...    the header do not start a drag).
    [Arguments]    ${selector}    ${distance}=260
    ${box}=    Get BoundingBox    ${selector}
    ${x}=    Evaluate    ${box}[x] + ${box}[width] / 2
    ${y}=    Evaluate    ${box}[y] + 8
    Mouse Move    ${x}    ${y}
    Mouse Button    down
    ${y2}=    Evaluate    ${y} + ${distance}
    Mouse Move    ${x}    ${y2}    steps=12
    Mouse Button    up

# ---------------------------------------------------------------- API: users and data
Register Api User
    [Documentation]    Creates a fresh account over the API (session alias `user`) and remembers its cookie.
    [Arguments]    ${prefix}=e2e    ${name}=Тест Користувач
    ${email}=    Unique Email    ${prefix}
    Create Session    user    ${BASE_URL}    verify=${False}
    ${body}=    Create Dictionary    name=${name}    email=${email}    password=${PASSWORD}
    ${resp}=    POST On Session    user    /api/auth/register    json=${body}
    ${token}=    Get From Dictionary    ${resp.cookies}    calorize_session
    Set Test Variable    ${USER_EMAIL}    ${email}
    Set Test Variable    ${USER_TOKEN}    ${token}
    Set Test Variable    ${USER_ID}    ${resp.json()}[id]
    RETURN    ${email}

Delete Api User
    [Documentation]    Teardown: removes the test account and everything it owns.
    Run Keyword And Ignore Error    DELETE On Session    user    /api/me    expected_status=any

Delete User By Credentials
    [Arguments]    ${email}
    Create Session    cleanup    ${BASE_URL}    verify=${False}
    ${body}=    Create Dictionary    email=${email}    password=${PASSWORD}
    ${resp}=    POST On Session    cleanup    /api/auth/login    json=${body}    expected_status=any
    IF    ${resp.status_code} == 200
        DELETE On Session    cleanup    /api/me    expected_status=any
    END

Api Get
    [Arguments]    ${path}    ${params}=${None}
    ${resp}=    GET On Session    user    ${path}    params=${params}
    RETURN    ${resp.json()}

Api Post
    [Arguments]    ${path}    ${body}=${None}
    ${resp}=    POST On Session    user    ${path}    json=${body}
    RETURN    ${resp.json()}

Api Put
    [Arguments]    ${path}    ${body}
    ${resp}=    PUT On Session    user    ${path}    json=${body}
    RETURN    ${resp.json()}

Api Patch
    [Arguments]    ${path}    ${body}
    ${resp}=    PATCH On Session    user    ${path}    json=${body}
    RETURN    ${resp.json()}

Give User A Chosen Ai Model
    [Arguments]    ${model}=claude-haiku-5-5
    ${key}=    Create Dictionary    provider=anthropic    api_key=${VALID_KEY}
    Api Put    /api/me/api-key    ${key}
    ${m}=    Create Dictionary    ai_model=${model}
    Api Patch    /api/me    ${m}

Give User A Plan
    [Arguments]    ${goal}=lose    ${weight}=85
    ${profile}=    Create Dictionary    sex=male    growth_cm=${180}    birthday_date=1995-05-15
    ...    activity_coefficient=${1.375}    goal=${goal}    pace=confident    target_kg=${75}    current_weight_kg=${weight}
    Api Put    /api/profile    ${profile}

Finish Onboarding Over Api
    Api Post    /api/profile/complete-onboarding

Create Onboarded Api User
    [Arguments]    ${prefix}=e2e
    Register Api User    ${prefix}
    Give User A Chosen Ai Model
    Give User A Plan
    Finish Onboarding Over Api

Start Browser Session For Api User
    [Documentation]    New context with the API user's session cookie, then opens the app at `path`.
    [Arguments]    ${path}=/
    Open Mobile Context
    Add Cookie    calorize_session    ${USER_TOKEN}    url=${BASE_URL}
    Open App    ${path}

Start As Onboarded User
    [Arguments]    ${path}=/
    Create Onboarded Api User
    Start Browser Session For Api User    ${path}

Start As User Without Onboarding
    [Arguments]    ${path}=/
    Register Api User    onb
    Start Browser Session For Api User    ${path}

End Test Session
    Close Browser Context
    Delete Api User

Add Food Over Api
    [Arguments]    ${day}    ${product}=Яблуко    ${grams}=100    ${kcal}=52    ${meal}=1
    ${b}=    Create Dictionary    date=${day}    meal=${meal}    grams=${grams}    product=${product}    calories=${kcal}
    ${entry}=    Api Post    /api/food-entries    ${b}
    RETURN    ${entry}

Mock Requests
    [Documentation]    Calls the fake AI server has received (see e2e/mock_ai/server.py).
    ${resp}=    GET    ${MOCK_URL}/__mock/requests
    RETURN    ${resp.json()}
