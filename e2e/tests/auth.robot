*** Settings ***
Documentation     Registration, login, logout and session handling.
Resource          ../resources/auth.resource
Suite Setup       Open Mobile Browser
Suite Teardown    Close Browser
Test Teardown     End Test Session
Force Tags        auth

*** Test Cases ***
Registration Should Not Submit A Too Short Password
    [Tags]    smoke
    Open Register Page
    ${email}=    Unique Email    short
    Set Test Variable    ${USER_EMAIL}    ${email}
    Fill Register Form    Коротка Пароль    ${email}    1234567
    Submit Auth Form
    ${valid}=    Evaluate JavaScript    ${{ 'css=[data-testid="auth-password"]' }}    (el) => el.validity.valid
    Should Not Be True    ${valid}
    Path Should Be    /register

Registration Should Reject An Email That Is Already Taken
    Register Api User    taken
    Open Register Page
    Fill Register Form    Дублікат    ${USER_EMAIL}    ${PASSWORD}
    Submit Auth Form
    Auth Error Should Be Shown
    Path Should Be    /register

New User Should Register And Land On The AI Assistant Step
    [Teardown]    Run Keywords    Close Browser Context    AND    Delete User By Credentials    ${NEW_EMAIL}
    Open Register Page
    ${NEW_EMAIL}=    Unique Email    new
    Set Test Variable    ${NEW_EMAIL}
    Fill Register Form    Нова Людина    ${NEW_EMAIL}    ${PASSWORD}
    Submit Auth Form
    Path Should Be    /onboarding/key
    Tid Should Be Visible    provider-anthropic
    Tid Should Be Visible    provider-gemini

Login Should Reject A Wrong Password
    Register Api User    wrongpw
    Open Login Page
    Log In Through The Form    ${USER_EMAIL}    not-the-password
    Auth Error Should Be Shown
    Path Should Be    /login

User Should Log In And Log Out
    [Tags]    smoke
    Create Onboarded Api User    login
    Open Login Page
    Log In Through The Form    ${USER_EMAIL}
    Diary Should Be Open
    Log Out From The Drawer

Session Should Survive A Page Reload
    Start As Onboarded User
    Diary Should Be Open
    Reload
    Diary Should Be Open
    Path Should Be    /

Anonymous Visitor Should Be Redirected To The Login Page
    Open Mobile Context
    Open App    /profile
    Path Should Be    /login
    Open App    /products
    Path Should Be    /login

Logged Out User Should Not Get Back In With The Browser Back Button
    Start As Onboarded User
    Diary Should Be Open
    Log Out From The Drawer
    Go Back
    Path Should Be    /login

Privacy Policy Should Be Reachable Without Signing In
    Open Privacy Page
    Tid Should Be Visible    privacy-page
    Path Should Be    /privacy

Login Page Should Link To The Privacy Policy
    Open Login Page
    Click Tid    privacy-link
    Tid Should Be Visible    privacy-page
    Path Should Be    /privacy
