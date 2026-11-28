*** Settings ***
Documentation     Antonia: chat through the composer, action cards, bottom sheet gestures and overlay behaviour.
...               The AI is the fake server in e2e/mock_ai (ANTHROPIC_BASE_URL), so answers are deterministic.
Resource          ../resources/antonia.resource
Resource          ../resources/diary.resource
Resource          ../resources/profile.resource
Suite Setup       Open Mobile Browser
Suite Teardown    Close Browser
Test Setup        Start As Onboarded User
Test Teardown     End Test Session
Force Tags        antonia

*** Test Cases ***
Antonia Should Log Food Through Chat And Link To The Diary Entry
    [Tags]    smoke
    Diary Should Be Open
    Send Message To Antonia    додай 200 г гречки на обід
    Antonia Sheet Should Be Open
    Wait For Elements State    css=[data-testid="chat-user-msg"]:has-text("гречки")    visible    timeout=10s
    Antonia Should Have Replied    Додала Гречка варена, 200 г
    Action Card Should Be Shown    food_added
    Open Action Card    food_added
    Antonia Sheet Should Be Closed
    Body Scroll Should Be Unlocked
    ${today}=    Kyiv Today
    ${url}=    Get Url
    Should Contain    ${url}    d=${today}
    Should Contain    ${url}    meal=
    Entry Should Be Listed    Гречка
    Eaten Calories Should Be    220

Antonia Chat Should Close On Swipe Down
    [Tags]    smoke
    Diary Should Be Open
    Send Message To Antonia    привіт
    Antonia Sheet Should Be Open
    Antonia Should Have Replied    Це тестова відповідь Антонії
    Drag Down With Pointer    ${{ 'css=[data-testid="antonia-handle"]' }}    280
    Antonia Sheet Should Be Closed
    Body Scroll Should Be Unlocked
    Path Should Be    /

Antonia Chat Should Close When The Content Is Pulled Down
    Diary Should Be Open
    Send Message To Antonia    привіт
    Antonia Should Have Replied    Це тестова відповідь Антонії
    Pull Down With Touch    ${{ 'css=[data-testid="antonia-body"]' }}    260
    Antonia Sheet Should Be Closed
    Body Scroll Should Be Unlocked

A Short Drag Should Bring The Antonia Sheet Back
    Diary Should Be Open
    Send Message To Antonia    привіт
    Antonia Should Have Replied    Це тестова відповідь Антонії
    Drag Down With Pointer    ${{ 'css=[data-testid="antonia-handle"]' }}    40
    Sleep    600ms
    Antonia Sheet Should Be Open

The Browser Back Button Should Close The Antonia Sheet
    Diary Should Be Open
    Send Message To Antonia    привіт
    Antonia Should Have Replied    Це тестова відповідь Антонії
    Go Back
    Antonia Sheet Should Be Closed
    Body Scroll Should Be Unlocked
    Path Should Be    /
    Diary Should Be Open

Page Scroll Should Not Stay Locked After Closing Overlays
    Diary Should Be Open
    # drawer
    Open Drawer
    Body Overflow Should Be Hidden
    Click Tid    nav-menu
    Tid Should Be Gone    drawer
    Body Scroll Should Be Unlocked
    # Antonia sheet closed with its own button
    Send Message To Antonia    привіт
    Antonia Should Have Replied    Це тестова відповідь Антонії
    Body Overflow Should Be Hidden
    Click Tid    antonia-collapse
    Antonia Sheet Should Be Closed
    Body Scroll Should Be Unlocked
    # scanner
    Click Tid    composer-camera
    Tid Should Be Visible    scanner
    Click Tid    scanner-close
    Tid Should Be Gone    scanner
    Body Scroll Should Be Unlocked
    # product sheet opened from a meal card
    Add Catalog Food To Meal    2    гречка    100
    Body Scroll Should Be Unlocked

Antonia History Should Be Cleared After Confirmation
    Diary Should Be Open
    Send Message To Antonia    привіт
    Antonia Should Have Replied    Це тестова відповідь Антонії
    ${before}=    Api Get    /api/chat/messages
    Length Should Be    ${before}    2
    Clear Antonia History
    Tid Should Be Gone    chat-user-msg
    ${after}=    Api Get    /api/chat/messages
    Length Should Be    ${after}    0

Antonia Should Show A Friendly Error When The Provider Is Rate Limited
    Diary Should Be Open
    Send Message To Antonia    __error_rate__
    Toast Should Be Shown    err
    Wait For Elements State    css=[data-testid="toast"][data-kind="err"]:has-text("rate limit")    visible    timeout=8s
    ${messages}=    Api Get    /api/chat/messages
    Length Should Be    ${messages}    0

Antonia Should Log Water And Weight From A Sentence
    Diary Should Be Open
    Send Message To Antonia    я випив 300 мл води
    Action Card Should Be Shown    water_added
    Wait Until Antonia Is Idle
    ${today}=    Kyiv Today
    ${water}=    Api Get    /api/water/${today}
    Should Be Equal As Integers    ${water}[water_ml]    300
    Send Message To Antonia    моя вага 83.5
    Action Card Should Be Shown    weight_logged
    Wait Until Antonia Is Idle
    ${plan}=    Api Get    /api/plan
    Should Be Equal As Numbers    ${plan}[current_weight_kg]    83.5

Antonia Should Remember Facts And Show Them In The Memory Page
    Diary Should Be Open
    Send Message To Antonia    запам'ятай: не їм глютен
    Action Card Should Be Shown    memory_saved
    Wait Until Antonia Is Idle
    Click Tid    antonia-collapse
    Antonia Sheet Should Be Closed
    Open App    /profile/memory
    Wait For Elements State    css=[data-testid="memory-item"]:has-text("не їм глютен")    visible    timeout=10s

Antonia Should Use The Model The User Chose
    Diary Should Be Open
    Send Message To Antonia    привіт
    Antonia Should Have Replied    Це тестова відповідь Антонії
    ${calls}=    Mock Requests
    ${chat}=    Evaluate    [c for c in $calls if c.get('kind') == 'chat']
    Should Not Be Empty    ${chat}
    Should Be Equal    ${chat}[-1][model]    claude-haiku-5-5
    Should Contain    ${chat}[-1][betas]    server-side-fallback

The Chat Page Back Button Should Fall Back To The Diary
    Open App    /chat
    Tid Should Be Visible    chat-page-title
    Click Tid    nav-back
    Path Should Be    /
    Diary Should Be Open

The Chat Page Should Keep The Conversation Across Navigation
    Open App    /chat
    Tid Should Be Visible    chat-page-title
    Send Message To Antonia    привіт
    Antonia Should Have Replied    Це тестова відповідь Антонії
    Go To Drawer Section    /stats
    Go To Drawer Section    /chat
    Antonia Should Have Replied    Це тестова відповідь Антонії

The Antonia Sheet Should Expand To The Full Chat Page
    Send Message To Antonia    привіт
    Antonia Sheet Should Be Open
    Antonia Should Have Replied    Це тестова відповідь Антонії
    Click Tid    antonia-expand
    Antonia Sheet Should Be Closed
    Path Should Be    /chat
    Tid Should Be Visible    chat-page-title
    Antonia Should Have Replied    Це тестова відповідь Антонії
    Body Scroll Should Be Unlocked

The Composer Expand Button Should Open The Full Chat
    Diary Should Be Open
    Click Tid    composer-expand
    Path Should Be    /chat
    Tid Should Be Visible    chat-page-title
    Tid Should Be Gone    composer-expand
    Click Tid    nav-back
    Path Should Be    /
    Diary Should Be Open
