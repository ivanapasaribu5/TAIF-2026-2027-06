<style>
  body {
    font-family: -apple-system, BlinkMacSystemFont, Roboto, Oxygen, Ubuntu, Cantarell, 'Open Sans', 'Helvetica Neue', sans-serif
  }
  p {
    color: #243658;
    font-size: 18px
  }

  .middle-box {
    z-index: 100;
    margin: 0 auto;
    padding-top: 40px;
    max-width: 500px !important;
    text-align: center;
    padding-bottom: 3rem!important;
  }
  .inner-box {
    background-color: #f8f9fa!important;
    padding: 3rem!important;
    border-radius: .25rem!important;
    box-shadow: 0 .5rem 1rem rgba(0,0,0,.15)!important;
  }
  .button {
    border: none;
    color: white;
    padding: 16px 32px;
    text-align: center;
    text-decoration: none;
    display: inline-block;
    font-size: 16px;
    margin: 4px 2px;
    transition-duration: 0.4s;
    cursor: pointer;
    background-color: #3355b5;
    border-radius: 5px;
  }
  .button:hover, .button:focus, .button.focus {
    background-color: #23449c;
  }
</style>
<body style="background-color: #f3f3f4">
  <div class="middle-box">
    <div class="inner-box">
      <div style="margin-bottom: 3rem!important;">
        <img src="https://i.ibb.co/QjdCCwH/ditenun-logo.png" alt="ditenun-logo" style="max-width: 100px">
      </div>
      <div style="text-align: left">
        <p>Kami telah menerima permohonan anda untuk mengganti kata sandi.</p>
        <p>Klik tombol di bawah untuk mengatur ulang sandi.</p>
        <div style="margin-bottom: 20px; margin: 3rem 0 !important; display: flex;">
          <a href="{{ $url }}" class="button btn-primary btn-lg block m-b p-3" style="margin: auto; max-width:300px;">Atur Ulang Kata Sandi</a>
        </div>
        <p>Apabila anda tidak meminta penggantian sandi, mohon beritahu kami segera dengan membalas email ini.</p>
        <p>Team DiTenun.</p>
      </div>
      <p class="m-t" style="font-size: 12px; text-align: center;"> <small>DiTenun &copy; 2020</small> </p>
    </div>
  </div>
</body>