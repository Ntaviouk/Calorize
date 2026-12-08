*** Settings ***
Documentation     Profile, data export/import, theme and language, drawer navigation, AI provider settings, account deletion.
Resource          ../resources/profile.resource
Resource          ../resources/diary.resource
Resource          ../resources/auth.resource
Suite Setup       Open Mobile Browser
Suite Teardown    Close Browser
Test Setup        Start As Onboarded User
Test Teardown     End Test Session
Force Tags        profile

*** Test Cases ***
Export Should Download A File With The Documented Top Level Keys
    [Tags]    smoke
    ${today}=    Kyiv Today
    Add Food Over Api    ${today}    Яблуко    100    52    1
    Open Profile
    ${download}=    Promise To Wait For Download    ${DOWNLOADS}${/}calorize-data.json
    Click Tid    profile-export
    ${file}=    Wait For    ${download}
    Should Be Equal    ${file}[suggestedFilename]    calorize-data.json
    ${data}=    Read Json File    ${file}[saveAs]
    ${keys}=    Get Top Level Keys    ${data}
    Should Be Equal    ${keys}    ${EXPORT_KEYS}
    Dictionary Should Contain Key    ${data}[profile]    mira_intro_seen_at
    Should Be Equal    ${data}[food_intake][0][product]    Яблуко
    Should Be Equal    ${data}[account][email]    ${USER_EMAIL}

Import Should Restore Entries From An Export File
    ${today}=    Kyiv Today
    Add Food Over Api    ${today}    Імпортована груша    150    80    1
    ${exported}=    Api Get    /api/export
    ${file}=    Set Variable    ${OUTPUT DIR}${/}import-source.json
    ${json}=    Evaluate    __import__('json').dumps($exported, ensure_ascii=False)
    Create File    ${file}    ${json}
    ${entry}=    Api Get    /api/diary/${today}
    ${id}=    Set Variable    ${entry}[meals][1][0][id]
    DELETE On Session    user    /api/food-entries/${id}
    Open Profile
    Upload File By Selector    ${{ 'css=[data-testid="profile-import-input"]' }}    ${file}
    Toast Should Be Shown    ok
    ${again}=    Api Get    /api/diary/${today}
    Should Be Equal    ${again}[meals][1][0][product]    Імпортована груша

The Language Toggle Should Switch The Interface Between Ukrainian And English
    Open Profile
    Document Language Should Be    uk
    ${uk}=    Get Attribute    ${{ 'css=[data-testid="nav-menu"]' }}    aria-label
    Should Be Equal    ${uk}    Меню
    Click Tid    profile-language
    Document Language Should Be    en
    Get Attribute    ${{ 'css=[data-testid="nav-menu"]' }}    aria-label    ==    Menu
    ${me}=    Api Get    /api/me
    Wait Until Keyword Succeeds    5s    300ms    User Locale Should Be    en
    Reload
    Document Language Should Be    en
    Click Tid    profile-language
    Document Language Should Be    uk
    Get Attribute    ${{ 'css=[data-testid="nav-menu"]' }}    aria-label    ==    Меню

The Theme Toggle Should Switch Between Dark And Light And Persist
    Diary Should Be Open
    Current Theme Should Be    dark
    Open Drawer
    Click Tid    drawer-theme
    Current Theme Should Be    light
    Wait Until Keyword Succeeds    5s    300ms    Profile Theme Should Be    light
    Reload
    Diary Should Be Open
    Current Theme Should Be    light
    Open Drawer
    Click Tid    drawer-theme
    Current Theme Should Be    dark

The Drawer Should Navigate Between Sections
    Diary Should Be Open
    Go To Drawer Section    /stats
    Go To Drawer Section    /products
    Go To Drawer Section    /peptides
    Go To Drawer Section    /profile
    Go To Drawer Section    /
    Diary Should Be Open
    Go Back
    Path Should Be    /profile
    Click Tid    nav-back
    Path Should Be    /peptides

The Api Key Screen Should Switch Provider And Model
    Open App    /profile/api-key
    Tid Should Be Visible    ai-active-provider
    Tid Text Should Contain    ai-active-model    claude-haiku-5-5
    # change the model of the active provider
    Click Tid    model-claude-sonnet-5-5
    Wait Until Keyword Succeeds    8s    300ms    Tid Text Should Contain    ai-active-model    claude-sonnet-5-5
    # add a Gemini key (validated by the fake Gemini API) and pick one of its models
    Click Tid    provider-key-toggle-gemini
    Fill Tid    api-key-input    ${VALID_KEY}
    Click Tid    provider-key-save
    Wait Until Keyword Succeeds    10s    300ms    Active Provider Should Be    gemini
    Tid Should Be Visible    model-gemini-3.1-flash-lite
    # retired 2.x models are hidden even though the API still lists them
    Wait For Elements State    css=[data-testid="model-gemini-2.5-flash"]    detached    timeout=3s
    Click Tid    model-gemini-3.1-flash-lite
    Wait Until Keyword Succeeds    8s    300ms    Tid Text Should Contain    ai-active-model    gemini-3.1-flash-lite
    # and back to Claude, which keeps its own key
    Click Tid    provider-use-anthropic
    Wait Until Keyword Succeeds    8s    300ms    Active Provider Should Be    anthropic

The Api Key Screen Should Reject An Invalid Key
    Open App    /profile/api-key
    Click Tid    provider-key-toggle-gemini
    Fill Tid    api-key-input    ${INVALID_KEY}
    Click Tid    provider-key-save
    Wait For Elements State    css=[data-testid="provider-card-gemini"] [role="alert"]    visible    timeout=10s
    ${me}=    Api Get    /api/me
    Should Be Equal    ${me}[ai_provider]    anthropic

A Gemini User Should Be Able To Chat Through The Fake Gemini Api
    ${key}=    Create Dictionary    provider=gemini    api_key=${VALID_KEY}
    Api Put    /api/me/api-key    ${key}
    ${model}=    Create Dictionary    ai_model=gemini-3.1-flash-lite
    Api Patch    /api/me    ${model}
    Open Diary
    Fill Tid    composer-input    привіт
    Click Tid    composer-send
    Wait For Elements State    css=[data-testid="chat-assistant-msg"]:has-text("Це тестова відповідь Антонії")    visible    timeout=20s

Account Should Be Deleted After A Double Confirmation
    Open Profile
    Click Tid    profile-delete
    Confirm Dialog Twice
    Path Should Be    /login
    Create Session    probe    ${BASE_URL}
    ${body}=    Create Dictionary    email=${USER_EMAIL}    password=${PASSWORD}
    ${resp}=    POST On Session    probe    /api/auth/login    json=${body}    expected_status=401

Desktop Sidebar Should Navigate Between Pages
    Close Browser Context
    Open Desktop Context
    Add Cookie    calorize_session    ${USER_TOKEN}    url=${BASE_URL}
    Open App    /
    Tid Should Be Visible    sidebar
    Wait For Elements State    css=[data-testid="nav-menu"]    hidden
    Click Tid    sidebar-link-/stats
    Path Should Be    /stats
    Click Tid    sidebar-link-/profile
    Path Should Be    /profile
    Click Tid    sidebar-link-/
    Path Should Be    /

*** Keywords ***
User Locale Should Be
    [Arguments]    ${locale}
    ${me}=    Api Get    /api/me
    Should Be Equal    ${me}[locale]    ${locale}

Profile Theme Should Be
    [Arguments]    ${theme}
    ${p}=    Api Get    /api/profile
    Should Be Equal    ${p}[theme]    ${theme}

Active Provider Should Be
    [Arguments]    ${provider}
    ${me}=    Api Get    /api/me
    Should Be Equal    ${me}[ai_provider]    ${provider}
